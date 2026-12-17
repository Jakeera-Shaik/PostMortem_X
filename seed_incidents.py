import os
from dotenv import load_dotenv
from hindsight_client import Hindsight

load_dotenv()

client = Hindsight(
    base_url=os.getenv("HINDSIGHT_API_URL"),
    api_key=os.getenv("HINDSIGHT_API_KEY")
)
bank_id = os.getenv("HINDSIGHT_BANK_ID", "postmortem-x")

incidents = [
    """INC-2026-114 (Nov 12, 2026) | Service: payments-api (AKS) | Error: 503 Gateway Timeout & Redis connection pool exhausted after deploy #412.
FAILED FIX: Restarting AKS pods caused a thundering herd and extended downtime by 18 minutes.
WINNING FIX: Run `redis-cli --scan --pattern "session:stale:*" | xargs redis-cli del` and bump `max_connections` to 500 in Azure Cache config. Resolved in 4 mins.""",

    """INC-2026-109 (Oct 28, 2026) | Service: auth-gateway | Error: HTTP 429 & JWT signature timeout spikes during morning traffic.
FAILED FIX: Scaling out replicas from 4 to 12 did NOT help because Azure Key Vault rate limits were saturated.
WINNING FIX: Enable 15-minute local JWKS caching via environment variable `JWKS_CACHE_TTL=900`. Resolved in 6 mins.""",

    """INC-2026-098 (Oct 14, 2026) | Service: order-processor | Error: Dead-letter queue spike on Azure Service Bus; duplicate webhook deliveries.
FAILED FIX: Increasing consumer concurrency triggered SQL deadlock errors on the `orders` table.
WINNING FIX: Temporarily pause the retry worker, deduplicate via `idempotency_key` index script, and set concurrency back to 4.""",

    """INC-2026-085 (Sep 29, 2026) | Service: checkout-web (App Service) | Error: OutOfMemoryException and sudden 502 Bad Gateway after promo banner rollout.
FAILED FIX: Clearing CDN cache alone did not stop the memory leak inside the Node.js SSR worker.
WINNING FIX: Roll back `banner-renderer` package from v2.4.1 to v2.3.8 and enable automatic heap snapshot at 80% memory.""",

    """INC-2026-072 (Sep 10, 2026) | Service: notification-worker | Error: SMTP connection refused / email queue stalled for 25 minutes.
FAILED FIX: Rotating the SendGrid API key had no effect because the issue was an outbound NSG firewall rule change.
WINNING FIX: Restore outbound TCP port 587 allow rule in Azure NSG `prod-worker-nsg`.""",

    """INC-2026-061 (Aug 21, 2026) | Service: inventory-sync | Error: Azure Cosmos DB HTTP 429 Request rate is large.
FAILED FIX: Re-running the full bulk sync job doubled the RU consumption and worsened throttling.
WINNING FIX: Switch sync script to exponential backoff batching (`batch_size=50`) and temporarily autoscale Cosmos DB to 4000 RU/s."""
]

for inc in incidents:
    client.retain(bank_id=bank_id, content=inc)
    print("Seeded:", inc.splitlines()[0])

print("All 6 incidents retained in Hindsight!")