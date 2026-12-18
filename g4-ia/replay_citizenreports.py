import argparse
import json
import uuid
from pathlib import Path
from urllib.request import Request, urlopen


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "citizenreports.json"


def main():
    parser = argparse.ArgumentParser(
        description="Create the synthetic CitizenReport fixture in Orion-LD."
    )
    parser.add_argument("orion_url", help="Orion-LD base URL")
    parser.add_argument("--tenant", default="natal")
    args = parser.parse_args()

    entities = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    run_id = uuid.uuid4().hex[:12]
    endpoint = f"{args.orion_url.rstrip('/')}/ngsi-ld/v1/entities"

    for index, template in enumerate(entities, start=1):
        entity = {**template}
        entity["id"] = (
            f"urn:ngsi-ld:CitizenReport:G4:synthetic-{run_id}-{index:02d}"
        )
        request = Request(
            endpoint,
            data=json.dumps(entity, ensure_ascii=False).encode("utf-8"),
            headers={
                "NGSILD-Tenant": args.tenant,
                "Content-Type": "application/ld+json",
                "Accept": "application/ld+json",
            },
            method="POST",
        )
        with urlopen(request, timeout=15) as response:
            print(f"{entity['id']}: HTTP {response.status}", flush=True)


if __name__ == "__main__":
    main()
