"""Figuras do modelo, das fases e dos resultados de cada caso calculado no PLAXIS ou no Slide, para a memória.

Duas fontes, as duas gravadas em <caso>/figuras/ e listadas em <caso>/figuras.json:
1. prints dos próprios programas (quando deu para capturar):
   - PLAXIS: o Output exporta a imagem de cada fase (deslocamento total) e da fase Safety (mecanismo de ruptura)
     durante a extração (extrair.py) [não testado no PLAXIS real];
   - Slide: o programa abre o SlideInterpret com o .slim calculado, espera o desenho e copia a janela
     (capturar_slide) [não testado no Slide real].
2. desenhos do programa (sempre): geometria do modelo e faixas escavadas (PLAXIS) ou modelo, grelha de centros
   e superfícies críticas (Slide), lidos dos arquivos do caso. Figuras coloridas.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

from . import estilo_fig as EF


def br(x, n=1):
    return f"{x:.{n}f}".replace(".", ",")


def _ler(arq):
    try:
        return json.loads(Path(arq).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _salvar(fig, arq):
    arq.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(arq, dpi=170, bbox_inches="tight")
    EF.plt().close(fig)
    return str(arq)


# ------------------------------------------------------------------ elementos comuns
def _modelo(ax, caso, etapas=False):
    """Regiões do modelo coloridas por camada (no PLAXIS, as faixas escavadas em etapas hachuradas), paramento e
    grampos."""
    from matplotlib.patches import Polygon as Poly
    from . import geometria as G
    g = {"contorno": caso["contorno"], "terreno": caso["terreno"], "camadas": caso["camadas"], "xc": caso.get("xc", 0.0)}
    cortes = caso.get("cortes_y") or []
    regs = G.regioes(g, cortes, incluir_escavado=bool(etapas))
    for r in regs:
        k = int(r["material"][1:]) - 1
        if r["escavado"]:
            ax.add_patch(Poly(r["pts"], closed=True, facecolor="white", edgecolor=EF.CINZA, lw=0.4, hatch="//"))
            xs, ys = zip(*r["pts"])
            ax.text(sum(xs) / len(xs), sum(ys) / len(ys), f"E{r['etapa'] + 1}", fontsize=7, ha="center", va="center")
        else:
            ax.add_patch(Poly(r["pts"], closed=True, facecolor=EF.CORES_CAMADAS[k % len(EF.CORES_CAMADAS)],
                              edgecolor="#8a7a5a", lw=0.4))
    xmin, ymin, xmax, ymax = caso["contorno"]
    for c in caso["camadas"]:
        yt, yb = c["y_topo"], max(c["y_base"], ymin)
        ax.text(xmax - 0.3, (min(yt, 0) + yb) / 2, c.get("nome", c.get("chave", "")), ha="right", va="center",
                fontsize=7.5, bbox=dict(fc="white", ec="black", lw=0.4, pad=1.5))
    xs, ys = zip(*caso["terreno"])
    ax.plot(xs, ys, color="black", lw=1.0)
    ax.plot([xmin, xmin, xmax, xmax], [-caso["H"], ymin, ymin, caso["terreno"][-1][1]], color="black", lw=0.8)
    ax.plot([0.0, caso.get("xc", 0.0)], [-caso["H"], 0.0], color=EF.CINZA_ESC, lw=3, solid_capstyle="butt")
    for k, gr in enumerate(caso.get("grampos") or []):
        (x0, y0), (x1, y1) = gr["p1"], gr["p2"]
        ax.plot([x0, x1], [y0, y1], color=EF.CORES[3], lw=1.3, label="grampos" if k == 0 else None)
        ax.text(x1 + 0.2, y1, gr["nome"], fontsize=6.5, va="center", color=EF.CORES[3])
    _na(ax, caso.get("nivel_agua"))
    _sobrecarga(ax, caso.get("sobrecarga"), caso.get("terreno"))
    ax.set_xlim(xmin - 0.5, xmax + 0.5)
    ax.set_ylim(ymin - 0.5, max(caso["terreno"][-1][1], 0.0) + 2.0)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")


def _na(ax, pts):
    if pts:
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=EF.AZUL, lw=0.9, ls=(0, (6, 3)))
        x, y = pts[-1]
        ax.plot([x - 1.0], [y + 0.25], marker="v", color=EF.AZUL, ms=5)
        ax.text(x - 1.4, y + 0.3, "NA", fontsize=7.5, ha="right")


def _sobrecarga(ax, sob, terreno=None):
    if sob and sob.get("q"):
        from . import geometria as G
        yt = (lambda x: G.y_topo(terreno, x)) if terreno else (lambda x: 0.0)
        for x in [sob["x1"] + k * (sob["x2"] - sob["x1"]) / 8 for k in range(9)]:
            ax.annotate("", (x, yt(x)), (x, yt(x) + 0.9), arrowprops=dict(arrowstyle="->", lw=0.6, color=EF.VERMELHO))
        xm = (sob["x1"] + sob["x2"]) / 2
        ax.text(xm, yt(xm) + 1.0, f"q = {br(sob['q'], 0)} kPa", ha="center", fontsize=7.5)


# ------------------------------------------------------------------ PLAXIS
def plaxis(caso_dir: Path):
    caso_dir = Path(caso_dir)
    info = _ler(caso_dir / "modelo_info.json") or {}
    res = _ler(caso_dir / "resultados.json") or {}
    caso = info.get("caso") or res.get("caso")
    if not caso:
        return []
    pf = caso_dir / "figuras"
    plt = EF.plt()
    figs = []
    fig, ax = plt.subplots(figsize=(9, 5.2))
    _modelo(ax, caso, etapas=True)
    fases = (info.get("nomes") or {}).get("fases") or []
    ax.set_title("Modelo do PLAXIS 2D: faixas escavadas em etapas (E1, E2, ...), paramento e grampos", fontsize=9)
    figs.append((_salvar(fig, pf / "plaxis_modelo.png"),
                 f"Modelo do PLAXIS 2D do caso {caso['id']}; fases: {', '.join(fases)}",
                 "elaborada pelo programa com os dados enviados ao PLAXIS"))
    for pr in res.get("prints") or []:
        if Path(pr["arquivo"]).exists():
            figs.append((pr["arquivo"], pr["legenda"], "PLAXIS 2D Output, imagem exportada pelo programa"))
    (caso_dir / "figuras.json").write_text(json.dumps(figs, ensure_ascii=False, indent=1), encoding="utf-8")
    return figs


# ------------------------------------------------------------------ Slide
NOMES_BUSCA = {"circular": "busca circular", "nao_circular": "busca não circular"}


def slide(caso_dir: Path, metodos=("spencer", "gle/morgenstern-price")):
    caso_dir = Path(caso_dir)
    res = _ler(caso_dir / "resultados.json") or {}
    caso = res.get("caso")
    if not caso:
        return []
    pf = caso_dir / "figuras"
    figs = []
    for pr in res.get("prints") or []:
        if Path(pr["arquivo"]).exists():
            figs.append((pr["arquivo"], pr["legenda"], "Slide 6.0, captura de tela feita pelo programa"))
    plt = EF.plt()
    fig, ax = plt.subplots(figsize=(9, 5.2))
    _modelo(ax, caso)
    g = caso.get("grelha")
    if g:
        ax.add_patch(plt.Rectangle((g[0], g[1]), g[2] - g[0], g[3] - g[1], fill=False, ec=EF.CORES[4], lw=0.8, ls="--"))
        ax.text(g[0], g[3] + 0.3, f"grelha de centros {int(g[4])} × {int(g[5])}", fontsize=7, color=EF.CORES[4])
        ax.set_ylim(None, max(g[3] + 1.5, 2))
    ax.set_title("Modelo do Slide: geometria, camadas, NA, sobrecarga, grampos (Soil Nail) e grelha de centros", fontsize=9)
    figs.append((_salvar(fig, pf / "slide_modelo.png"),
                 f"Modelo do Slide do caso {caso['id']} (equilíbrio limite)",
                 "elaborada pelo programa com os dados do .slim enviado ao Slide"))
    for busca, b in (res.get("buscas") or {}).items():
        ms = b.get("metodos") or {}
        if not ms:
            continue
        fig, ax = plt.subplots(figsize=(9, 5.2))
        _modelo(ax, caso)
        k = 0
        for chave in metodos:
            m = ms.get(chave)
            if m and m.get("superficie"):
                xs, ys = zip(*m["superficie"])
                ax.plot(xs, ys, color=EF.CORES[[1, 3, 4, 5][k % 4]], lw=1.8, ls=EF.LINHAS[k],
                        label=f"{m['nome']}: FS = {br(m['FS'], 3)}")
                k += 1
        if k:
            ax.legend(loc="lower right", fontsize=7.5)
        ax.set_title(f"Superfície crítica, {NOMES_BUSCA.get(busca, busca)}", fontsize=9)
        figs.append((_salvar(fig, pf / f"slide_superficie_{busca}.png"),
                     f"Superfície crítica da {NOMES_BUSCA.get(busca, busca)} (Spencer e GLE/Morgenstern-Price) "
                     "sobre o modelo", "Slide, resultado lido do .s01 e desenhado pelo programa"))
    (caso_dir / "figuras.json").write_text(json.dumps(figs, ensure_ascii=False, indent=1), encoding="utf-8")
    return figs


# ------------------------------------------------------------------ captura de tela do Slide
INSTALACOES_SLIDE = [Path("C:/Program Files (x86)/Rocscience/Slide 6.0"), Path("C:/Program Files/Rocscience/Slide 6.0")]


def interpret_slide(slide_exe):
    """SlideInterpret.exe da mesma pasta do Slide.exe escolhido pelo usuário (sempre esse executável)."""
    return Path(slide_exe).parent / "SlideInterpret.exe"


def _env_slide():
    """PATH com a instalação do Slide 6.0 no fim: a cópia na área de trabalho acha lá as DLLs que faltam
    (ex.: htmlayout.dll), sem copiar nada para a pasta do usuário."""
    import os
    env = dict(os.environ)
    extra = [str(d) for d in INSTALACOES_SLIDE if d.exists()]
    env["PATH"] = env.get("PATH", "") + (";" + ";".join(extra) if extra else "")
    return env


def capturar_slide(slim: Path, destino: Path, exe_interpret: Path, espera=15.0, log=print, metodo=None):
    """Abre o .slim no executável dado (SlideInterpret para o resultado, Slide para o modelo), maximiza, copia a
    janela para PNG (colorido) e fecha.

    Precisa da área de trabalho livre por uns segundos (a janela vai para a frente)."""
    import ctypes
    import subprocess
    from ctypes import wintypes
    try:
        from PIL import ImageGrab
    except ImportError:
        log("  captura do Slide: falta o Pillow")
        return None
    if not Path(exe_interpret).exists():
        log(f"  captura do Slide: não achei {exe_interpret}")
        return None
    proc = subprocess.Popen([str(exe_interpret), str(slim)], env=_env_slide())
    user32 = ctypes.windll.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def janelas():
        achadas = []

        def cb(hwnd, _):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == proc.pid and user32.IsWindowVisible(hwnd):
                r = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                achadas.append((max(r.right - r.left, 0) * max(r.bottom - r.top, 0), hwnd))
            return True
        user32.EnumWindows(WNDENUMPROC(cb), 0)
        return sorted(achadas, reverse=True)
    try:
        t0 = time.time()
        js = []
        while time.time() - t0 < espera:
            js = janelas()
            if js and js[0][0] > 200 * 200:
                break
            time.sleep(0.5)
        if not js:
            log("  captura do Slide: a janela não apareceu")
            return None
        hwnd = js[0][1]
        user32.ShowWindow(hwnd, 3)          # maximiza
        user32.SetForegroundWindow(hwnd)
        time.sleep(max(espera - (time.time() - t0), 5.0))   # tempo para abrir o arquivo e desenhar o resultado
        hwnd = (janelas() or [(0, hwnd)])[0][1]
        if metodo and _escolher_metodo(hwnd, metodo):
            time.sleep(3.0)
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        img = _printwindow(hwnd)            # conteúdo da janela, mesmo atrás de outras
        if img is None:
            if not (r.right - r.left > 200 and r.bottom - r.top > 200 and r.left > -10000):
                log("  captura do Slide: janela sem tamanho válido")
                return None
            caixa = (max(r.left, 0) + 8, max(r.top, 0) + 8, r.right - 8, r.bottom - 8)
            img = ImageGrab.grab(bbox=caixa, all_screens=True)
        destino.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").save(destino)
        return str(destino)
    except Exception as e:  # noqa: BLE001
        log(f"  captura do Slide falhou: {type(e).__name__}: {e}")
        return None
    finally:
        try:
            proc.terminate()
        except Exception:  # noqa: BLE001
            pass


def _printwindow(hwnd):
    """Copia a janela pelo PrintWindow (PW_RENDERFULLCONTENT), sem depender de ela estar na frente."""
    import ctypes
    from ctypes import wintypes
    try:
        from PIL import Image
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        if w < 200 or h < 200:
            return None
        hdc_w = user32.GetWindowDC(hwnd)
        hdc = gdi32.CreateCompatibleDC(hdc_w)
        bmp = gdi32.CreateCompatibleBitmap(hdc_w, w, h)
        gdi32.SelectObject(hdc, bmp)
        ok = user32.PrintWindow(hwnd, hdc, 2)

        class BIH(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                        ("biClrImportant", wintypes.DWORD)]
        bi = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(hdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(hdc)
        user32.ReleaseDC(hwnd, hdc_w)
        if not ok:
            return None
        img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
        m = 8 if user32.IsZoomed(hwnd) else 0        # borda invisível da janela maximizada
        img = img.crop((m, m, w - m, h - m))
        if img.convert("L").getextrema()[1] < 10:     # tudo preto: a janela não desenhou
            return None
        return img
    except Exception:  # noqa: BLE001
        return None


def _escolher_metodo(hwnd, nome):
    """No SlideInterpret, escolhe o método na caixa da barra de ferramentas (ex.: 'Spencer'). True se trocou."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    CB_GETCOUNT, CB_GETLBTEXT, CB_GETLBTEXTLEN, CB_SETCURSEL = 0x0146, 0x0148, 0x0149, 0x014E
    WM_COMMAND, CBN_SELCHANGE = 0x0111, 1
    combos = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _):
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, cls, 64)
        if cls.value.lower() == "combobox":
            combos.append(h)
        return True
    user32.EnumChildWindows(hwnd, WNDENUMPROC(cb), 0)
    for c in combos:
        n = user32.SendMessageW(c, CB_GETCOUNT, 0, 0)
        for i in range(max(n, 0)):
            L = user32.SendMessageW(c, CB_GETLBTEXTLEN, i, 0)
            if L <= 0 or L > 200:
                continue
            b = ctypes.create_unicode_buffer(L + 1)
            user32.SendMessageW(c, CB_GETLBTEXT, i, b)
            if b.value.lower().startswith(nome.lower()):
                user32.SendMessageW(c, CB_SETCURSEL, i, 0)
                cid = user32.GetDlgCtrlID(c)
                user32.SendMessageW(user32.GetParent(c), WM_COMMAND, (CBN_SELCHANGE << 16) | (cid & 0xFFFF), c)
                return True
    return False


# ----------------------------------------------------------------------------- tabelas do Slide (Info Viewer)
CMD_INFO_VIEWER = 44104      # SlideInterpret: Analysis > Info Viewer
CMD_COPIAR = 57634           # Edit > Copy (copia o relatório do Info Viewer em HTML)
SECOES_INFO = {"Material Properties": "slide_tabela_materiais", "Support Properties": "slide_tabela_suportes"}
LEGENDAS_INFO = {"Material Properties": "Tabela de propriedades dos materiais do Slide (Material Properties, Info Viewer)",
                 "Support Properties": "Tabela de propriedades dos grampos no Slide (Support Properties: Soil Nail, "
                                       "Info Viewer)"}


def _html_clipboard():
    import ctypes
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.GetClipboardData.restype = ctypes.c_void_p
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalSize.restype = ctypes.c_size_t
    fmt = u.RegisterClipboardFormatW("HTML Format")
    if not u.OpenClipboard(0):
        return None
    try:
        h = u.GetClipboardData(fmt)
        if not h:
            return None
        ptr = k.GlobalLock(ctypes.c_void_p(h))
        dado = ctypes.string_at(ptr, k.GlobalSize(ctypes.c_void_p(h)))
        k.GlobalUnlock(ctypes.c_void_p(h))
        return dado.decode("utf-8", "replace")
    finally:
        u.CloseClipboard()


def _secoes_info(html):
    """Corta do relatório do Info Viewer o estilo e as seções Material Properties e Support Properties."""
    import re
    estilo = re.search(r"<style.*?</style>", html, re.S)
    marcas = [(m.start(), m.group(1).strip()) for m in
              re.finditer(r'<p>(?:<br>)?<b><i><font style= "color:#000080; font-size:14pt">([^<]+)<', html)]
    out = {}
    for i, (ini, nome) in enumerate(marcas):
        if nome in SECOES_INFO:
            fim = marcas[i + 1][0] if i + 1 < len(marcas) else len(html)
            out[nome] = html[ini:fim]
    return (estilo.group(0) if estilo else ""), out


def _html_para_png(html_arq: Path, png: Path, largura=760):
    import subprocess
    from .documento import _navegador
    nav = _navegador()
    if not nav:
        return None
    subprocess.run([nav, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={largura},2400",
                    "--force-device-scale-factor=2", f"--screenshot={png}", html_arq.resolve().as_uri()],
                   capture_output=True, timeout=90)
    if not png.exists():
        return None
    from PIL import Image, ImageChops
    img = Image.open(png).convert("RGB")
    fundo = Image.new("RGB", img.size, (255, 255, 255))
    caixa = ImageChops.difference(img, fundo).getbbox()
    if caixa:
        img = img.crop((0, 0, min(img.width, caixa[2] + 24), min(img.height, caixa[3] + 24)))
    img.save(png)
    return png


def tabelas_slide(slim: Path, pasta: Path, exe_interpret: Path, espera=12.0, log=print):
    """Abre o .slim no SlideInterpret, abre o Info Viewer, copia o relatório (Edit > Copy) e transforma as tabelas
    'Material Properties' e 'Support Properties' do próprio Slide em imagens. Devolve {nome: png}."""
    import ctypes
    import subprocess
    from ctypes import wintypes
    if not Path(exe_interpret).exists():
        log(f"  tabelas do Slide: não achei {exe_interpret}")
        return {}
    u = ctypes.windll.user32
    proc = subprocess.Popen([str(exe_interpret), str(slim)], env=_env_slide())
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def janela():
        achadas = []

        def cb(hwnd, _):
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == proc.pid and u.IsWindowVisible(hwnd):
                r = wintypes.RECT()
                u.GetWindowRect(hwnd, ctypes.byref(r))
                achadas.append(((r.right - r.left) * (r.bottom - r.top), hwnd))
            return True
        u.EnumWindows(WNDENUMPROC(cb), 0)
        return max(achadas)[1] if achadas else None
    try:
        t0, hwnd = time.time(), None
        while time.time() - t0 < espera and hwnd is None:
            hwnd = janela()
            time.sleep(0.5)
        if hwnd is None:
            log("  tabelas do Slide: a janela não apareceu")
            return {}
        time.sleep(max(espera - (time.time() - t0), 4.0))
        html = None
        for _ in range(3):
            if u.OpenClipboard(0):
                u.EmptyClipboard()
                u.CloseClipboard()
            u.PostMessageW(hwnd, 0x0111, CMD_INFO_VIEWER, 0)
            time.sleep(4.0)
            u.PostMessageW(hwnd, 0x0111, CMD_COPIAR, 0)
            time.sleep(2.0)
            html = _html_clipboard()
            if html and "Material Properties" in html:
                break
        if not html:
            log("  tabelas do Slide: o Info Viewer não copiou o relatório")
            return {}
        estilo, secoes = _secoes_info(html)
        pasta.mkdir(parents=True, exist_ok=True)
        out = {}
        for nome, base in SECOES_INFO.items():
            if nome not in secoes:
                continue
            arq = pasta / f"{base}.html"
            arq.write_text(f"<!DOCTYPE html><html><head><meta charset='utf-8'>{estilo}</head><body>{secoes[nome]}"
                           "</body></html>", encoding="utf-8")
            png = _html_para_png(arq, pasta / f"{base}.png")
            if png:
                out[nome] = png
        return out
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            pass
