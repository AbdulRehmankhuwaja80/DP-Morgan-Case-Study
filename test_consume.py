import uuid
from streaming.config import TOPIC_MARKET_DATA_RAW
from streaming.kafka_utils import get_consumer
from streaming.consume_market_data import process_snapshot

group_id = f"afr-market-bounded-{uuid.uuid4()}"
consumer = get_consumer(TOPIC_MARKET_DATA_RAW, group_id, from_beginning=True)

print(f"Consuming from {TOPIC_MARKET_DATA_RAW} with group {group_id}...")
messages_processed = 0

for message in consumer:
    source = message.key
    snapshot = message.value
    try:
        process_snapshot(source, snapshot)
        messages_processed += 1
        if messages_processed >= 3:
            print(f"\nProcessed {messages_processed} market snapshots. Done.")
            break
    except Exception as e:
        print(f"[consumer] ERROR processing {source} snapshot: {e}")

consumer.close()
