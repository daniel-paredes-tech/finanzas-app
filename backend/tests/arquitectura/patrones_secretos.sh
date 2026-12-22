# Patrones de secretos de la fitness function FF-24 (test_sin_secretos.py, ADR 0035).
# Vinieron del hook sin-secretos.sh de los subagentes, retirado en el ADR 0037. No se ejecuta: el
# test lee los dos bloques con el mismo formato que tenía el hook (expresiones de grep -E).

patrones=(
  -e '(AKIA|ASIA)[0-9A-Z]{16}'
  -e '-----BEGIN [A-Z ]*PRIVATE KEY-----'
  -e 'aws_secret_access_key[[:space:]]*='
  -e 'eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{100,}'
  -e '--(temporary-password|password)[ =]+[^<"$'"'"'[:space:]]'
)
case "$ruta" in
  *.test.ts|*.test.tsx|*/backend/tests/*|backend/tests/*|*/frontend/src/pruebas/*|frontend/src/pruebas/*) ;;
  *) patrones+=(
       -e '"(Temporary)?[Pp]assword"[[:space:]]*:[[:space:]]*"[^<$"]'
       -e '^[[:space:]]*(temporary_?)?password:[[:space:]]*[^<$"'"'"'[:space:]]'
     ) ;;
esac
