"""Executa uma tarefa de manutenção com as bibliotecas da versão preparada."""
import runpy
import sys
from pathlib import Path

root=Path(r'C:\HSGPonto')
if sys.version_info[:2]==(3,13):
    sys.path.insert(0,str(root/'updates/security/libs'))
sys.path.insert(0,str(root/'updates/security/app'))
sys.argv=sys.argv[1:]
runpy.run_path(sys.argv[0],run_name='__main__')
