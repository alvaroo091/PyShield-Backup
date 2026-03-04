# Cloud Backup Automático

Script Python para compactar uma pasta local e fazer upload para um bucket AWS S3.

Instalação

1. Crie um ambiente virtual Python e instale dependências:

```bash
python -m venv .venv
source .venv/bin/activate  # ou .venv\Scripts\activate no Windows
pip install -r requirements.txt
```

Configurar credenciais

Copie `.env.example` para `.env` e preencha com as credenciais e bucket.

Uso

```bash
python -m cloud_backup.backup <caminho_da_pasta> --format tar.gz
```

Opções principais:
- `--format`: `tar.gz` (padrão) ou `zip`
- `--bucket`: sobrescreve `S3_BUCKET` do `.env`
- `--prefix`: sobrescreve `S3_PREFIX` do `.env`

Log

O script gera `backup.log` na pasta `cloud_backup` com informações das operações.
