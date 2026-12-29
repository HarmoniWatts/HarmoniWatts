#!/usr/bin/env bash
# =============================================================================
# Apagado automático diario desde la propia VM, para las regiones donde Azure no
# ofrece el servicio de auto-shutdown (ej. chilecentral).
#
# La VM usa su identidad administrada para desasignarse (deja de cobrarse el cómputo;
# un `poweroff` normal no basta). El rol solo permite esa acción sobre esa VM.
#
# Uso (Git Bash, con `az login` hecho): infra/azure/auto-apagado-vm.sh
# Lo llama provision.sh cuando hace falta; se puede volver a ejecutar sin problema.
# =============================================================================
set -euo pipefail
export MSYS_NO_PATHCONV=1

RG="${RG:-rg-harmoniwatts}"
VM="${VM:-vm-harmoniwatts}"
SHUTDOWN_UTC="${SHUTDOWN_UTC:-0400}"
ROLE="HarmoniWatts - apagar VM"

VM_ID="$(az vm show -g "$RG" -n "$VM" --query id -o tsv | tr -d '\r')"
RG_ID="$(az group show -n "$RG" --query id -o tsv | tr -d '\r')"
az vm identity assign -g "$RG" -n "$VM" -o none
PRINCIPAL_ID="$(az vm show -g "$RG" -n "$VM" --query identity.principalId -o tsv | tr -d '\r')"

if [ -z "$(az role definition list --name "$ROLE" --scope "$RG_ID" --query '[].name' -o tsv)" ]; then
  az role definition create -o none --role-definition "{
    \"Name\": \"$ROLE\",
    \"Description\": \"Solo permite desasignar la VM\",
    \"Actions\": [\"Microsoft.Compute/virtualMachines/deallocate/action\"],
    \"AssignableScopes\": [\"$RG_ID\"]
  }"
fi
# El rol y la identidad recién creados pueden tardar en propagarse
for i in $(seq 1 12); do
  if az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
       --role "$ROLE" --scope "$VM_ID" -o none 2>/dev/null; then
    break
  fi
  [ "$i" = 12 ] && { echo "No se pudo asignar el rol de apagado a la VM" >&2; exit 1; }
  sleep 10
done

read -r -d '' REMOTE <<'EOS' || true
set -eu
cat > /usr/local/sbin/apagar-vm-azure <<'SH'
#!/bin/sh
# Desasigna esta VM con su identidad administrada (infra/azure/auto-apagado-vm.sh)
set -eu
TOKEN="$(curl -fsS -H Metadata:true 'http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://management.azure.com/' \
  | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')"
curl -fsS --retry 3 -X POST -H "Authorization: Bearer $TOKEN" -H 'Content-Length: 0' \
  "https://management.azure.com__VM_ID__/deallocate?api-version=2024-07-01"
SH
chmod 700 /usr/local/sbin/apagar-vm-azure
cat > /etc/systemd/system/apagar-vm-azure.service <<'UNIT'
[Unit]
Description=Desasigna la VM de Azure
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/apagar-vm-azure
UNIT
cat > /etc/systemd/system/apagar-vm-azure.timer <<'UNIT'
[Unit]
Description=Apagado diario de la VM de Azure
[Timer]
OnCalendar=*-*-* __HORA__:00 UTC
AccuracySec=1min
# Sin Persistent: si la VM estaba apagada a esa hora, no debe apagarse al encenderla
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now apagar-vm-azure.timer
systemctl list-timers apagar-vm-azure.timer --no-pager | head -2
echo "apagado diario listo"
EOS
REMOTE="${REMOTE//__VM_ID__/$VM_ID}"
REMOTE="${REMOTE//__HORA__/${SHUTDOWN_UTC:0:2}:${SHUTDOWN_UTC:2:2}}"
out="$(az vm run-command invoke -g "$RG" -n "$VM" --command-id RunShellScript --scripts "$REMOTE" \
  --query 'value[0].message' -o tsv)"
echo "$out"
echo "$out" | grep -q 'apagado diario listo' || { echo "No se pudo programar el apagado (ver arriba)." >&2; exit 1; }
