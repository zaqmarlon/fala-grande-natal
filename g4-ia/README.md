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
e os IDs das entidades recebidas. Para conferir a entrega, publique um
relato de teste no mesmo tenant e procure o ID dele nos logs.
