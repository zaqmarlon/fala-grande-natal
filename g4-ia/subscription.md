# Testar a subscription do G4 no Orion

Com o Orion e o serviço `g4-ia` rodando na rede Docker `fala-g1`, defina a URL
do Orion:

```bash
ORION='https://miniature-meme-gxg94q656w9f75x-1026.app.github.dev'
```

## Criar a subscription

O ID abaixo é fixo. Se a subscription já existir, o Orion pode responder
`409 Conflict`; nesse caso, reutilize a subscription existente ou remova-a
antes de recriá-la.

```bash
curl -i -X POST "$ORION/ngsi-ld/v1/subscriptions" \
  -H 'NGSILD-Tenant: natal' \
  -H 'Content-Type: application/ld+json' \
  -H 'Accept: application/ld+json' \
  -d '{
    "id": "urn:ngsi-ld:Subscription:G4:CitizenReport:natal",
    "type": "Subscription",
    "entities": [{"type": "CitizenReport"}],
    "notification": {
      "endpoint": {
        "uri": "http://g4-ia:8000/notifications",
        "accept": "application/ld+json"
      }
    },
    "@context": "http://g1-context/context.jsonld"
  }'
```

## Enviar um CitizenReport de teste

O ID é gerado com a hora atual para permitir repetir o teste sem conflito.
O relato é fictício e serve apenas para verificar a entrega.

```bash
TEST_ID="urn:ngsi-ld:CitizenReport:G4:teste-$(date -u +%Y%m%dT%H%M%SZ)"

curl -i -X POST "$ORION/ngsi-ld/v1/entities" \
  -H 'NGSILD-Tenant: natal' \
  -H 'Content-Type: application/ld+json' \
  -H 'Accept: application/ld+json' \
  --data-binary @- <<JSON
{
  "id": "$TEST_ID",
  "type": "CitizenReport",
  "theme": {"type": "Property", "value": "transito"},
  "description": {"type": "Property", "value": "Teste de subscription G4; não representa ocorrência real."},
  "channel": {"type": "Property", "value": "teste"},
  "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Natal"},
  "location": {
    "type": "GeoProperty",
    "value": {"type": "Point", "coordinates": [-35.2094, -5.7945]}
  },
  "@context": "http://g1-context/context.jsonld"
}
JSON
```

## Conferir a notificação

Em outro terminal, confira os logs do webhook:

```bash
docker compose logs -f g4-ia
```

O Orion deve responder `201 Created` ao criar a entidade. Nos logs do G4,
procure o ID de teste e uma resposta `204` do webhook.

Cada notificação recebida também é gravada no SQLite em
`/data/notifications.sqlite`, no volume Docker `g4-data`, com seu horário de
recebimento em UTC. O banco permanece ao recriar o container; `docker compose
down -v` remove o volume e os registros.

## Consultar notificações recebidas

O endpoint GET filtra pelo tipo de subscription e retorna as mais recentes
primeiro. `limit` é opcional (padrão 10, máximo 100). Rode dentro do container
do G4:

```bash
docker compose exec -T g4-ia python -c \
  'from urllib.request import urlopen; print(urlopen("http://127.0.0.1:8000/notifications?type=CitizenReport&limit=10").read().decode())'
```

Os tipos aceitos são `CitizenReport`, `TrafficFlowObserved` e `Alert`.

## Recriar os 50 relatos sintéticos

O arquivo `fixtures/citizenreports.json` contém 50 relatos fictícios. Para
publicá-los novamente no Orion do tenant Natal, rode na pasta `g4-ia`:

```bash
python replay_citizenreports.py "$ORION" --tenant natal
```

O script gera IDs novos a cada execução. Ele publica as entidades no Orion;
não rode se não quiser inserir os 50 relatos de teste naquele momento.
