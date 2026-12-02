import os
import sys
import time
import subprocess
import datetime
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq


# Evita caracteres quebrados (ex: "â¬‡") no terminal do Windows
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


# =========================
# Configuração
# =========================

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv(
    "GROQ_MODEL",
    "whisper-large-v3"
)

if not GROQ_API_KEY:
    raise Exception(
        "GROQ_API_KEY não encontrada no .env"
    )


client = Groq(
    api_key=GROQ_API_KEY
)


BASE_DIR = Path(__file__).parent

TEMP_DIR = BASE_DIR / "temp"
OUTPUT_DIR = BASE_DIR / "transcripts"


TEMP_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)


# Áudio mono 16 kHz a 32 kbps: o Whisper reamostra para 16 kHz de qualquer
# forma, então não há perda de precisão para fala e o arquivo fica com
# metade do tamanho do 64 kbps (limite da Groq: 25 MB).
AUDIO_BITRATE = os.getenv("AUDIO_BITRATE", "32k")

# Margem de segurança abaixo do limite de 25 MB da Groq
MAX_UPLOAD_BYTES = int(
    float(os.getenv("MAX_UPLOAD_MB", "24")) * 1024 * 1024
)

# Trechos maiores que isso são divididos automaticamente
CHUNK_SECONDS = int(os.getenv("CHUNK_SEGUNDOS", "900"))

# Segundos repetidos nas emendas (0 = corte seco no silêncio)
OVERLAP_SECONDS = int(os.getenv("OVERLAP_SEGUNDOS", "0"))

# Silêncio mínimo para servir de ponto de corte (segundos)
SILENCIO_MINIMO = float(os.getenv("SILENCIO_MINIMO", "0.6"))

# Tentativas em caso de limite de requisições (429) ou erro do servidor
MAX_TENTATIVAS = 5


# =========================
# Funções
# =========================


def normalizar_tempo(t):
    """
    Aceita:
    48:51
    1:16:30

    Converte para:
    HH:MM:SS
    """

    partes = t.split(":")

    if len(partes) == 2:
        return "00:" + t

    return t



def tempo_para_segundos(t):
    """Converte HH:MM:SS em segundos."""

    partes = [int(p) for p in normalizar_tempo(t).split(":")]

    if len(partes) == 3:
        return partes[0] * 3600 + partes[1] * 60 + partes[2]

    return partes[0] * 60 + partes[1]



def baixar_audio(url):

    arquivo = TEMP_DIR / "live_audio.m4a"

    print("\n⬇ Baixando áudio da live...")

    comando = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--remote-components",
        "ejs:github",
        "-f",
        "bestaudio[language^=pt]/bestaudio",
        "-x",
        "--audio-format",
        "m4a",
        "-o",
        str(arquivo),
        url
    ]

    subprocess.run(
        comando,
        check=True
    )

    return arquivo



def cortar_audio(
        entrada,
        inicio,
        fim
):

    saida = TEMP_DIR / "trecho.mp3"

    print("\n✂ Cortando trecho...")


    comando = [
        "ffmpeg",
        "-y",
        "-ss",
        inicio,
        "-to",
        fim,
        "-i",
        str(entrada),
        "-vn",
        "-ar",
        "16000",
        "-ac",
        "1",
        "-b:a",
        AUDIO_BITRATE,
        str(saida)
    ]


    subprocess.run(
        comando,
        check=True
    )


    return saida



def detectar_silencias(audio, limite_db=-35):

    comando = [
        "ffmpeg",
        "-i",
        str(audio),
        "-af",
        f"silencedetect=noise={limite_db}dB:d={SILENCIO_MINIMO}",
        "-f",
        "null",
        "-"
    ]

    resultado = subprocess.run(
        comando,
        capture_output=True,
        text=True
    )

    silencios = []
    inicio = None

    for linha in resultado.stderr.splitlines():

        if "silence_start:" in linha:

            try:
                inicio = float(
                    linha.split("silence_start:")[1].strip().split()[0]
                )
            except ValueError:
                inicio = None

        elif "silence_end:" in linha and inicio is not None:

            try:
                fim = float(
                    linha.split("silence_end:")[1].strip().split()[0]
                )
            except ValueError:
                inicio = None
                continue

            silencios.append((inicio, fim))
            inicio = None

    return silencios



def escolher_corte(alvo, silencios, minimo, maximo):

    """
    Escolhe o silêncio mais próximo do alvo, para não cortar palavra.
    """

    melhores = []

    for inicio, fim in silencios:

        meio = (inicio + fim) / 2

        if minimo <= meio <= maximo:
            melhores.append((abs(meio - alvo), meio))

    if not melhores:
        return alvo

    return min(melhores)[1]



def dividir_audio(audio, duracao):

    partes = []

    print("\n🔗 Procurando pausas para dividir o áudio...")

    silencios = detectar_silencias(audio)

    print(f"   {len(silencios)} pausas encontradas")

    # Limites entre um trecho e outro
    limites = [0]

    for i in range(1, (duracao + CHUNK_SECONDS - 1) // CHUNK_SECONDS):

        alvo = i * CHUNK_SECONDS

        limites.append(
            escolher_corte(
                alvo,
                silencios,
                max(limites[-1] + 60, alvo - 60),
                min(duracao - 60, alvo + 60)
            )
        )

    limites.append(duracao)

    for i in range(len(limites) - 1):

        inicio = max(0, limites[i] - OVERLAP_SECONDS)

        fim = min(duracao, limites[i + 1])

        duracao_parte = fim - inicio

        if duracao_parte <= 0:
            continue

        parte = TEMP_DIR / f"parte_{i + 1:02d}.mp3"

        comando = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            str(inicio),
            "-t",
            str(duracao_parte),
            "-i",
            str(audio),
            "-c",
            "copy",
            str(parte)
        ]

        subprocess.run(
            comando,
            check=True
        )

        partes.append(
            (i + 1, inicio, parte)
        )

    return partes



def transcrever(audio):

    print("\n🎤 Enviando para Whisper...")


    with open(
        audio,
        "rb"
    ) as arquivo:


        resultado = client.audio.transcriptions.create(
            file=arquivo,
            model=GROQ_MODEL,
            response_format="text"
        )


    return resultado



def transcrever_com_tentativas(audio):

    for tentativa in range(1, MAX_TENTATIVAS + 1):

        try:

            return str(transcrever(audio)).strip()

        except Exception as erro:

            if tentativa == MAX_TENTATIVAS:
                raise

            espera = 2 ** tentativa

            print(
                f"\n⚠ Falha ({erro}). "
                f"Tentando de novo em {espera}s..."
            )

            time.sleep(espera)



def _palavras(texto):

    # Só letras e dígitos, para comparar emendas sem depender de pontuação
    return "".join(
        c.lower() if c.isalnum() else " "
        for c in texto
    ).split()



def juntar_textos(acumulado, novo):

    """
    Remove a fala repetida na emenda de dois trechos com sobreposição.
    """

    if not acumulado:
        return novo

    palavras_a = acumulado.split()
    palavras_b = novo.split()

    limite = min(
        40,
        len(palavras_a),
        len(palavras_b)
    )

    normalizadas_a = _palavras(acumulado)
    normalizadas_b = _palavras(novo)

    for k in range(limite, 1, -1):

        if normalizadas_a[-k:] == normalizadas_b[:k]:

            # Descarta as k primeiras palavras do trecho novo
            return acumulado + " " + " ".join(palavras_b[k:])

    return acumulado + " " + novo



def salvar(texto):

    nome = datetime.datetime.now().strftime(
        "transcricao_%Y-%m-%d_%H-%M.txt"
    )

    arquivo = OUTPUT_DIR / nome


    with open(
        arquivo,
        "w",
        encoding="utf-8"
    ) as f:

        f.write(texto)


    return arquivo



def limpar():

    for arquivo in TEMP_DIR.iterdir():

        try:
            arquivo.unlink()

        except:
            pass



# =========================
# Programa principal
# =========================


def main():

    print("="*50)
    print(" YAH TRANSCRIBER - PARTE 1")
    print("="*50)


    url = input(
        "\nLink do YouTube: "
    )


    inicio = input(
        "Tempo inicial (ex: 48:51): "
    )


    fim = input(
        "Tempo final (ex: 1:16:30): "
    )


    inicio = normalizar_tempo(inicio)
    fim = normalizar_tempo(fim)


    try:

        segundos_inicio = tempo_para_segundos(inicio)
        segundos_fim = tempo_para_segundos(fim)

        if segundos_fim <= segundos_inicio:
            raise Exception(
                "O tempo final precisa ser maior que o inicial."
            )

        duracao = segundos_fim - segundos_inicio


        audio = baixar_audio(url)


        trecho = cortar_audio(
            audio,
            inicio,
            fim
        )


        tamanho = os.path.getsize(trecho)


        if tamanho <= MAX_UPLOAD_BYTES:

            texto = transcrever_com_tentativas(
                trecho
            )

        else:

            print(
                "\n🔗 Trecho longo "
                f"({tamanho / 1024 / 1024:.1f} MB): "
                "dividindo em partes..."
            )


            partes = dividir_audio(
                trecho,
                duracao
            )


            texto = ""


            for numero, inicio_parte, arquivo_parte in partes:

                print(
                    f"\n🎤 Parte {numero}/{len(partes)} "
                    f"(a partir de {int(inicio_parte) // 60:02d}:"
                    f"{int(inicio_parte) % 60:02d})..."
                )


                texto_parte = transcrever_com_tentativas(
                    arquivo_parte
                )

                print(
                    "   começa: "
                    + " ".join(texto_parte.split()[:8])
                )
                print(
                    "   termina: "
                    + " ".join(texto_parte.split()[-8:])
                )

                texto = juntar_textos(
                    texto,
                    texto_parte
                )


        arquivo = salvar(
            texto
        )


        limpar()


        print("\n==============================")
        print("✔ CONCLUÍDO")
        print("==============================")

        print(
            f"\nTranscrição salva em:\n{arquivo}"
        )


    except Exception as erro:

        print("\nERRO:")
        print(erro)



if __name__ == "__main__":
    main()
