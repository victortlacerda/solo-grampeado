"""Fluxo completo do programa PLAXIS com um plxscripting falso (sem o PLAXIS). Números inventados: só testa o fluxo."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "testes" / "fakes"))
sys.path.insert(0, str(RAIZ))

from grampo import entrada as E, fluxo as F  # noqa: E402
from grampo.plaxis.motor import MotorPlaxis  # noqa: E402

for q in (10.0, 0.0):
    p = E.padrao("plaxis")
    p.update(nome=f"teste PLAXIS falso q{q:g}", plaxis_python="", plaxis_senha="teste", n_software=2,
             rodadas=2, q=q, v_LH="0.8, 1.0", v_S="1.5", v_d="25", v_i="15", u_max_mm=0)
    r = F.executar(p, MotorPlaxis())
    assert r["analisadas"], "nenhuma alternativa analisada"
    for a in r["analisadas"]:
        print(a["id"], a["FS"], a["u_max_mm"], a["recalque_mm"], a["aprovado"], a["motivos"])
    print("arquivos:", r["arquivos"])
print("OK")
