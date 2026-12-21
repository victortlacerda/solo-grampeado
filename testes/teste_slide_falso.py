"""Fluxo completo do programa Slide com o aslidew falso (sem o Slide). Números inventados: só testa o fluxo."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from grampo import entrada as E, fluxo as F  # noqa: E402
from grampo.slide.motor import MotorSlide  # noqa: E402

p = E.padrao("slide")
p.update(nome="teste Slide falso", slide_aslide=str(RAIZ / "testes" / "aslidew_falso.py"), slide_capturar_tela="não",
         n_software=2, rodadas=1, v_LH="0.8, 1.0", v_S="1.5", v_d="25", v_i="15")
r = F.executar(p, MotorSlide())
assert r["analisadas"], "nenhuma alternativa analisada"
for a in r["analisadas"]:
    print(a["id"], a["FS"], a["governa"], a["aprovado"], a["motivos"])
print("arquivos:", r["arquivos"])
print("OK")
