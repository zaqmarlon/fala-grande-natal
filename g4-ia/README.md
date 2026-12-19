# G4 · IA

Com o G1 em execução, rode na pasta `g4-ia`:

```bash
docker compose up -d
docker compose logs -f g4-ia
```

Cadastre a assinatura no Orion-LD do município com o tipo `CitizenReport`
e o endpoint `http://g4-ia:8000/notifications`. Use o cabeçalho
`NGSILD-Tenant` correspondente e o contexto
`http://g1-context/context.jsonld`.

O webhook responde com HTTP 204 e registra nos logs o ID da assinatura
e os IDs das entidades recebidas. Cada notificação completa também é salva
na tabela `notifications`, no arquivo `/data/notifications.sqlite` dentro
do container. O volume Docker `g4-data` mantém o banco ao recriar o container;
`docker compose down -v` também apaga esse volume.

Para conferir a entrega, publique um relato de teste no mesmo tenant e procure
o ID dele nos logs. Se o webhook não conseguir gravar a notificação, responde
HTTP 500 para que a falha não seja sinalizada como uma entrega bem-sucedida.

## Consultar notificações

O endpoint `GET /notifications` aceita `type` (`CitizenReport`,
`TrafficFlowObserved` ou `Alert`) e `limit` (padrão 10, máximo 100). Ele retorna
as notificações mais recentes primeiro e inclui o payload completo salvo no
SQLite. Por exemplo, de dentro de um container conectado à rede `fala-g1`:

```bash
curl 'http://g4-ia:8000/notifications?type=CitizenReport&limit=10'
```

Para consultar a partir do container do G4:

```bash
docker compose exec -T g4-ia python -c \
  'from urllib.request import urlopen; print(urlopen("http://127.0.0.1:8000/notifications?type=CitizenReport&limit=10").read().decode())'
```

O serviço não publica a porta 8000 no host; mantenha esse endpoint restrito à
rede interna, pois os payloads podem conter relatos de cidadãos.

## Gerar e publicar uma síntese

Configure `GROQ_API_KEY` no arquivo `.env` dentro da pasta `g4-ia` (não
versione esse arquivo) e recrie o container para carregar a chave:

```bash
docker compose up -d --force-recreate g4-ia
```

O endpoint `POST /summaries` seleciona os 10 relatos mais recentes do tenant
configurado em `ORION_TENANT` (padrão `natal`), solicita uma síntese ao modelo
configurado em `GROQ_MODEL` e publica uma entidade `DiscussionSummary` no Orion
de `ORION_URL` (padrão `http://orion-natal:1026`). O schema exige uma
municipalidade; se os relatos apontarem para mais de uma, a publicação é
recusada.

Para acioná-lo de dentro da rede Docker `fala-g1`:

```bash
curl -i -X POST 'http://g4-ia:8000/summaries'
```

Se estiver no host do Codespace, acione o endpoint pelo container:

```bash
docker compose exec -T g4-ia python -c \
  'from urllib.request import Request, urlopen; request=Request("http://127.0.0.1:8000/summaries", data=b"", method="POST"); response=urlopen(request); print(response.status, response.read().decode())'
```

O endpoint envia ao Groq somente tema e descrição, removendo padrões comuns
de e-mail, telefone, CPF, links e @usuários; IDs, localização e pseudônimos
não são enviados. Essa filtragem não detecta todo dado pessoal: mantenha os
relatos anonimizados conforme as regras do G3. A chamada ao endpoint aciona
uma transmissão externa; não a exponha publicamente.

## Recriar relatos sintéticos

`fixtures/citizenreports.json` contém 50 relatos fictícios, marcados como
sintéticos e sem dados pessoais. Para criá-los no tenant `natal` (ou outro
tenant compatível com os dados do fixture), passe a URL base do Orion:

```bash
ORION_URL='https://<codespace>-1026.app.github.dev'
python replay_citizenreports.py "$ORION_URL" --tenant natal
```

O script cria as entidades uma a uma e gera IDs novos a cada execução, assim
é possível repetir sem conflito. Ele não é executado ao iniciar o webhook.

## Testes

Na pasta `g4-ia`, instale as dependências de teste e rode a suíte:

```bash
python -m pip install -r requirements-test.txt
python -m unittest -v
```

O teste de `POST /summaries` valida o JSON enviado ao Orion com o schema
`../contrato/schemas/DiscussionSummary.schema.json` do repositório. As chamadas
ao Groq e ao Orion são simuladas.
