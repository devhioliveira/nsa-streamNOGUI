"""
Liturgia Scheduler — roda todo dia via cron/Task Scheduler
Lógica de dias:
  - Sábado  → pega a liturgia do DOMINGO (folheto da missa de sábado = domingo)
  - Domingo → pega a liturgia do DOMINGO mesmo
  - Demais  → pega a liturgia do dia atual

Saída: pasta ./output/<YYYY-MM-DD>/ com as imagens .png
O Express serve os arquivos estáticos dessa pasta.
"""

import sys
import subprocess


# ------------------------------------------------------------------------------------------
# AUTO-INSTALAÇÃO — garante dependências no primeiro uso
# ------------------------------------------------------------------------------------------

def install_if_missing(package: str, import_name: str = None) -> None:
    """Tenta importar o pacote; se falhar, instala via pip."""
    name = import_name or package
    try:
        __import__(name)
    except ImportError:
        print(f"[setup] Instalando '{package}'...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", package])


REQUIRED_PACKAGES = [
    ("Pillow", "PIL"),
    ("selenium", "selenium"),
    ("beautifulsoup4", "bs4"),
    ("chromedriver-autoinstaller", "chromedriver_autoinstaller"),
    ("requests", "requests"),
]

for pkg, imp in REQUIRED_PACKAGES:
    install_if_missing(pkg, imp)


# ------------------------------------------------------------------------------------------
# IMPORTS REAIS (após garantir instalação)
# ------------------------------------------------------------------------------------------

import os
import time
import logging
from datetime import date, timedelta
from PIL import Image, ImageFont, ImageDraw
from selenium import webdriver
from selenium.webdriver.support.ui import WebDriverWait
from bs4 import BeautifulSoup
import chromedriver_autoinstaller


# ------------------------------------------------------------------------------------------
# CONFIGURAÇÃO DE LOG — tudo vai pro console + arquivo
# ------------------------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("liturgia.log", encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)


# ------------------------------------------------------------------------------------------
# CONSTANTES
# ------------------------------------------------------------------------------------------

BASE_URL = "https://www.paulus.com.br/portal/liturgia-diaria/"
RESOURCES_DIR = "./Resources"
OUTPUT_BASE_DIR = "./output"
FONT_PATH = os.path.join(RESOURCES_DIR, "Fontes", "arial_bold.TTF")

# Mapeamento português → nome do arquivo de fundo
COLOR_MAP = {
    "branco": "white",
    "verde": "green",
    "vermelho": "red",
    "roxo": "purple",
    "rosa": "pink",
    "azul": "blue",
}


# ------------------------------------------------------------------------------------------
# LÓGICA DE DATA — decide quantos dias avançar no site
# ------------------------------------------------------------------------------------------

def get_day_offset() -> int:
    """
    Retorna quantas páginas de 'próximo dia' precisamos navegar.
    Sábado (weekday=5) → 1 avanço (pegar domingo)
    Domingo (weekday=6) → 0 (já é domingo)
    Demais              → 0
    """
    today = date.today()
    weekday = today.weekday()  # 0=Seg ... 5=Sáb, 6=Dom

    if weekday == 5:  # Sábado
        log.info("Hoje é sábado — pegando liturgia de DOMINGO.")
        return 1

    log.info(f"Dia normal ({today.strftime('%A')}) — pegando liturgia de hoje.")
    return 0


def get_target_date(offset: int) -> str:
    """Retorna a data alvo como string YYYY-MM-DD para nomear a pasta de saída."""
    return (date.today() + timedelta(days=offset)).strftime("%Y-%m-%d")


# ------------------------------------------------------------------------------------------
# SCRAPER
# ------------------------------------------------------------------------------------------

class LiturgiaScraper:
    def __init__(self, headless: bool = True):
        chromedriver_autoinstaller.install("./")

        options = webdriver.ChromeOptions()
        if headless:
            options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1920,1080")

        self.browser = webdriver.Chrome(options=options)
        self.wait = WebDriverWait(self.browser, 10)

    # --- helpers internos ---

    def _get_text(self, xpath: str, default: str = "") -> str:
        try:
            return self.browser.find_element("xpath", xpath).text.strip()
        except Exception:
            return default

    def _get_html(self, by: str, value: str):
        try:
            return self.browser.find_element(by, value).get_attribute("outerHTML")
        except Exception:
            return None

    # --- navegação ---

    def open(self, url: str) -> None:
        self.browser.get(url)

    def go_next_day(self) -> bool:
        """Clica na seta de 'próximo dia' e retorna True se conseguiu."""
        try:
            html = self._get_html("id", "nextpost")
            if not html:
                return False
            soup = BeautifulSoup(html, "html.parser")
            link = soup.find("a")
            if link and link.has_attr("href"):
                self.browser.get(link["href"])
                time.sleep(2)  # aguarda carregamento
                return True
            return False
        except Exception as e:
            log.error(f"Erro ao navegar para próximo dia: {e}")
            return False

    # --- extração ---

    def get_day_title(self) -> str:
        return self._get_text('//*[@id="interno"]/div[2]')

    def get_liturgical_season(self) -> tuple[str, str]:
        """Retorna (tempo_liturgico, cor_liturgica)."""
        html = self._get_html("id", "texto")
        if not html:
            return "Tempo não encontrado", "Cor não encontrada"

        soup = BeautifulSoup(html, "html.parser")
        paragraphs = soup.find_all("p")
        season = paragraphs[0].text if paragraphs else ""
        color = ""
        for p in paragraphs:
            if "(" in p.text:
                color = p.text
                break
        return season, color

    def _get_psalm_response(self, soup) -> str:
        divs = soup.find_all("div", {"class": "subtitulo-liturgia"})
        for div in divs:
            if "Salmo" in div.text or "Sl" in div.text:
                nxt = div.find_next_sibling(["p", "b"])
                if nxt:
                    return nxt.get_text(strip=True)
        return ""

    def get_liturgy(self) -> list:
        """Retorna [primeira, salmo, segunda, evangelho, resposta_salmo]."""
        html = self._get_html("tag name", "body")
        if not html:
            return []

        soup = BeautifulSoup(html, "html.parser")
        divs = soup.find_all("div", {"class": "subtitulo-liturgia"})

        data = {"primeira": "", "salmo": "", "segunda": "", "evangelho": ""}
        psalm_response = self._get_psalm_response(soup)

        for div in divs:
            text = div.get_text(strip=True).lower()
            if "primeira leitura" in text:
                data["primeira"] = div.get_text(strip=True)
            elif "segunda leitura" in text:
                data["segunda"] = div.get_text(strip=True)
            elif "salmo" in text or text.startswith("sl"):
                data["salmo"] = div.get_text(strip=True)
            elif "evangelho" in text:
                data["evangelho"] = div.get_text(strip=True)

        return [data["primeira"], data["salmo"], data["segunda"], data["evangelho"], psalm_response]

    def close(self) -> None:
        self.browser.quit()


# ------------------------------------------------------------------------------------------
# GERADOR DE IMAGENS
# ------------------------------------------------------------------------------------------

def _resolve_colors(color_str: str) -> tuple[str, str]:
    """
    Retorna (cor_texto_1, cor_texto_2) com base na cor litúrgica.
    Fundo branco usa texto preto; outros usam branco + a própria cor.
    """
    if color_str == "white":
        return "black", "black"
    return "white", color_str


def _load_fonts() -> tuple:
    """Carrega as fontes; cai para a padrão se o arquivo não existir."""
    try:
        font_main = ImageFont.truetype(FONT_PATH, 20, encoding="utf-8")
        font_psalm = ImageFont.truetype(FONT_PATH, 18, encoding="utf-8")
        return font_main, font_psalm
    except IOError:
        log.warning("Fonte não encontrada — usando fonte padrão do Pillow.")
        default = ImageFont.load_default()
        return default, default


def _center_text(draw, text: str, y: int, font, img_width: int, color: str) -> None:
    """Desenha texto centralizado horizontalmente."""
    if not text:
        return
    bbox = draw.textbbox((0, 0), text, font=font)
    x = (img_width - (bbox[2] - bbox[0])) / 2
    draw.text((x, y), text, font=font, fill=color)


def create_images(info_liturgy: list, output_dir: str) -> None:
    """
    Gera todas as imagens da liturgia e salva em output_dir.
    info_liturgy = [titulo, tempo, cor, primeira, salmo, segunda, evangelho, resposta_salmo]
    """
    # --- validação básica ---
    if len(info_liturgy) < 6:
        log.error("Dados insuficientes para gerar imagens.")
        return

    os.makedirs(output_dir, exist_ok=True)

    # Salva os dados em txt para auditoria
    txt_path = os.path.join(output_dir, "informacoes.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        for item in info_liturgy:
            f.write(f"{item}\n")

    # --- extração dos campos ---
    first_reading = info_liturgy[3]
    psalm_ref     = info_liturgy[4]
    psalm_response = info_liturgy[-1]
    gospel        = info_liturgy[-2]

    second_reading = ""
    season_raw = str(info_liturgy[1])

    # Domingo: adiciona "DOMINGO" ao texto do tempo se ainda não tiver
    if "DOMINGO" in str(info_liturgy[0]).upper():
        if len(info_liturgy) > 5:
            second_reading = info_liturgy[5]
        if season_raw and season_raw[0].isdigit() and "DOMINGO" not in season_raw.upper():
            season_raw = season_raw[:2] + " DOMINGO" + season_raw[2:]

    season_title = season_raw.title()

    # --- cor litúrgica ---
    bg_color = "white"
    color_info = str(info_liturgy[2]).lower()
    for pt, en in COLOR_MAP.items():
        if pt in color_info:
            bg_color = en
            break

    text_color_1, text_color_2 = _resolve_colors(bg_color)
    font_main, font_psalm = _load_fonts()

    # --- definição dos cards ---
    liturgy_cards = [
        ("Primeira Leitura", first_reading,  season_title, False),
        ("Salmo",            psalm_ref,       psalm_response, True),
        ("Segunda Leitura",  second_reading,  season_title, False),
        ("Evangelho",        gospel,          season_title, False),
    ]

    extra_cards = [
        "Canto de Entrada", "Ato Penitencial", "Glória a Deus",
        "Canto da Comunhão", "Rito do Ofertório", "Preces da Assembleia",
        "Liturgia Eucarística", "Profissão de Fé", "Preparação das Oferendas",
        "Oração Eucarística", "Rito da Comunhão",
    ]

    # --- função interna de renderização ---
    def render_card(filename: str, top_text: str, bottom_text: str, is_psalm: bool = False) -> None:
        # Segunda leitura vazia = não gera o card
        if filename == "Segunda Leitura" and not top_text:
            log.info("Segunda leitura ausente — card ignorado.")
            return

        bg_path = os.path.join(RESOURCES_DIR, "Imagens", f"{bg_color}.png")
        if not os.path.exists(bg_path):
            log.error(f"Imagem de fundo não encontrada: {bg_path}")
            return

        try:
            img = Image.open(bg_path)
            draw = ImageDraw.Draw(img)
            img_w, _ = img.size

            draw.text((165, 12), top_text, font=font_main, fill=text_color_1)

            if is_psalm:
                bbox = draw.textbbox((0, 0), bottom_text, font=font_main)
                text_w = bbox[2] - bbox[0]

                # Quebra a resposta do salmo se for muito longa
                if text_w > img_w * 0.80:
                    mid = len(bottom_text) // 2
                    split = bottom_text.rfind(" ", 0, mid)
                    if split == -1:
                        split = bottom_text.find(" ", mid)

                    if split != -1:
                        _center_text(draw, bottom_text[:split].strip(), 52,  font_psalm, img_w, text_color_2)
                        _center_text(draw, bottom_text[split:].strip(), 77, font_psalm, img_w, text_color_2)
                    else:
                        _center_text(draw, bottom_text, 56, font_psalm, img_w, text_color_2)
                else:
                    _center_text(draw, bottom_text, 56, font_main, img_w, text_color_2)
            else:
                _center_text(draw, bottom_text, 62, font_main, img_w, text_color_2)

            out_path = os.path.join(output_dir, f"{filename}.png")
            img.save(out_path)
            img.close()
            log.info(f"  ✓ {filename}.png")
        except Exception as e:
            log.error(f"Erro ao gerar '{filename}': {e}")

    # --- renderiza tudo ---
    log.info("Gerando cards de liturgia...")
    for name, top, bottom, psalm_flag in liturgy_cards:
        render_card(name, top, bottom, psalm_flag)

    log.info("Gerando cards extras...")
    for card in extra_cards:
        render_card(card, card, season_title)

    total = len(liturgy_cards) + len(extra_cards)
    log.info(f"Concluído! {total} imagens salvas em '{output_dir}'")


# ------------------------------------------------------------------------------------------
# ENTRY POINT — executado pelo cron/Task Scheduler
# ------------------------------------------------------------------------------------------

def main() -> None:
    log.info("=" * 60)
    log.info("LITURGIA SCHEDULER — iniciando")
    log.info("=" * 60)

    offset = get_day_offset()
    target_date = get_target_date(offset)
    output_dir = os.path.join(OUTPUT_BASE_DIR, target_date)

    log.info(f"Data alvo: {target_date} | Pasta de saída: {output_dir}")

    scraper = None
    try:
        scraper = LiturgiaScraper(headless=True)
        scraper.open(BASE_URL)

        # Navega para o dia correto (0 = hoje, 1 = amanhã/domingo no sábado)
        for i in range(offset):
            log.info(f"Avançando dia ({i + 1}/{offset})...")
            if not scraper.go_next_day():
                raise RuntimeError("Não foi possível navegar para o dia alvo.")

        log.info("Coletando dados da página...")
        day_title         = scraper.get_day_title()
        season, color_raw = scraper.get_liturgical_season()
        liturgy_data      = scraper.get_liturgy()

        log.info(f"Título: {day_title}")
        log.info(f"Tempo:  {season.split(chr(10))[0]}")
        log.info(f"Cor:    {color_raw}")

        # Monta a lista no formato esperado por create_images
        info_liturgy = [
            day_title,
            season.split("\n")[0],
            color_raw,
            liturgy_data[0],  # primeira leitura
            liturgy_data[1],  # salmo
            liturgy_data[2],  # segunda leitura
            liturgy_data[3],  # evangelho
            liturgy_data[4],  # resposta do salmo
        ]

        create_images(info_liturgy, output_dir)

    except Exception as e:
        log.error(f"FALHA GERAL: {e}", exc_info=True)
        sys.exit(1)
    finally:
        if scraper:
            scraper.close()
            log.info("Navegador fechado.")

    log.info("Scheduler finalizado com sucesso.")


if __name__ == "__main__":
    main()