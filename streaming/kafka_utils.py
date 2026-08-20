"""
kafka_utils.py

Thin wrappers around kafka-python's KafkaProducer/KafkaConsumer, with
JSON serialization built in so producer/consumer scripts don't repeat
the same boilerplate.
"""

import json

from kafka import KafkaConsumer, KafkaProducer

try:
    from kafka.serializer import DefaultSerializer, Deserializer, Serializer
except ImportError:  # kafka-python 2.x
    DefaultSerializer = Deserializer = Serializer = None

from streaming.config import KAFKA_BOOTSTRAP_SERVERS


if Serializer is None:
    json_value_serializer = lambda v: json.dumps(v, default=str).encode("utf-8")
    json_value_deserializer = lambda v: json.loads(v.decode("utf-8"))
    string_serializer = lambda k: k.encode("utf-8") if k else None
    string_deserializer = lambda k: k.decode("utf-8") if k else None
else:
    class JsonValueSerializer(Serializer):
        def serialize(self, topic, headers, data):
            if data is None:
                return None
            return json.dumps(data, default=str).encode("utf-8")

    class JsonValueDeserializer(Deserializer):
        def deserialize(self, topic, headers, data):
            if data is None:
                return None
            return json.loads(data.decode("utf-8"))

    json_value_serializer = JsonValueSerializer()
    json_value_deserializer = JsonValueDeserializer()
    string_serializer = DefaultSerializer()
    string_deserializer = DefaultSerializer()


def get_producer() -> KafkaProducer:
    return KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        value_serializer=json_value_serializer,
        key_serializer=string_serializer,
    )


def get_consumer(topic: str, group_id: str, from_beginning: bool = True) -> KafkaConsumer:
    return KafkaConsumer(
        topic,
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        group_id=group_id,
        value_deserializer=json_value_deserializer,
        key_deserializer=string_deserializer,
        auto_offset_reset="earliest" if from_beginning else "latest",
        enable_auto_commit=True,
    )
