#!/bin/bash
# setup.sh — rode UMA VEZ no servidor para preparar o ambiente

set -e  # para tudo se der erro

PROJECT_DIR="/home/paroquia/nsa-streamNOGUI"
VENV_DIR="$PROJECT_DIR/venv"

echo "[setup] Entrando no diretório do projeto..."
cd "$PROJECT_DIR"

echo "[setup] Criando virtual environment..."
python3 -m venv "$VENV_DIR"

echo "[setup] Ativando venv e instalando dependências..."
"$VENV_DIR/bin/pip" install --upgrade pip
"$VENV_DIR/bin/pip" install \
    Pillow \
    selenium \
    beautifulsoup4 \
    chromedriver-autoinstaller \
    requests

echo ""
echo "✅ Setup concluído!"
echo ""
echo "👉 Adicione esta linha no crontab (crontab -e):"
echo ""
echo "0 0 * * * $VENV_DIR/bin/python $PROJECT_DIR/liturgia_scheduler.py >> /var/log/liturgia.log 2>&1"
echo ""