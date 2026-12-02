# YAH Transcriber

Aplicação em Python para baixar um trecho de áudio de uma live ou vídeo do YouTube e gerar sua transcrição.

O programa solicita:

- Link do vídeo ou live do YouTube;
- Tempo inicial do trecho;
- Tempo final do trecho.

Em seguida, baixa o áudio, recorta o período informado e realiza a transcrição.

---

## Funcionalidades

- Download de áudio de vídeos e lives do YouTube;
- Seleção de intervalo por tempo inicial e final;
- Transcrição de áudio usando a API da Groq;
- Divisão automática de trechos longos, sem cortar palavras no meio;
- Nova tentativa automática em caso de limite de requisições da API;
- Organização de arquivos temporários na pasta `temp`;
- Salvamento das transcrições na pasta `transcripts`.

---

## Como usar

1. Execute `instalar.bat` uma vez para criar o ambiente Python e instalar as dependências;
2. Preencha o `.env` com `GROQ_API_KEY=sua_chave` (obtida em https://console.groq.com/keys);
3. Execute `youtube_transcriber.bat` e informe link, tempo inicial e tempo final.

O FFmpeg precisa estar instalado e disponível no PATH.

---

## Trechos longos

A API da Groq aceita no máximo 25 MB por arquivo (100 MB no plano dev). Para caber mais áudio:

- O trecho é convertido para MP3 mono 16 kHz a 32 kbps, o que dá cerca de 106 minutos por envio e não perde precisão, porque o Whisper reamostra para 16 kHz de qualquer forma;
- Se o arquivo ainda passar de 24 MB, o programa divide o áudio em blocos de 15 minutos, procurando uma pausa (silêncio) próxima de cada limite para não cortar palavra, transcreve parte por parte e junta tudo em um único `.txt`.

Variáveis opcionais no `.env`:

| Variável | Padrão | Para que serve |
| --- | --- | --- |
| `GROQ_MODEL` | `whisper-large-v3` | Modelo de transcrição (`whisper-large-v3` ou `whisper-large-v3-turbo`) |
| `AUDIO_BITRATE` | `32k` | Bitrate do MP3 enviado |
| `MAX_UPLOAD_MB` | `24` | Tamanho máximo antes de dividir |
| `CHUNK_SEGUNDOS` | `900` | Duração de cada bloco, em segundos |

---

## Tecnologias utilizadas

- [Python](https://www.python.org/)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- API da [Groq](https://console.groq.com/)
- FFmpeg

---

## Estrutura do projeto

```text
youtube_transcriber/
├── .env                  # Variáveis de ambiente e chave da API (não enviar ao GitHub)
├── .gitignore
├── README.md
├── requirements.txt      # Dependências Python
├── transcriber.py        # Programa principal
├── teste_groq.py         # Teste de conexão/transcrição com a Groq
├── temp/                 # Arquivos temporários de áudio
└── transcripts/          # Transcrições geradas
```
