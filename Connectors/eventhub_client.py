import os
import json
import logging
from typing import List, Dict, Any
import asyncio
from datetime import datetime
from azure.eventhub.aio import EventHubProducerClient
from azure.eventhub import EventData

logger = logging.getLogger("eventhub_client")

class EventStreamer:
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(EventStreamer, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
            
        self.connection_string = os.getenv("EVENTHUB_CONNECTION_STRING", "")
        self.eventhub_name = os.getenv("EVENTHUB_NAME", "")
        self.producer: EventHubProducerClient | None = None
        
        self.audit_log_path = os.path.join("logs", "clickstream_audit.jsonl")
        os.makedirs(os.path.dirname(self.audit_log_path), exist_ok=True)
        
        self._initialized = True

    async def start(self):
        """Initializes the connection to Azure Event Hub."""
        if not self.connection_string or not self.eventhub_name:
            logger.warning("[EVENTHUB] Missing EVENTHUB_CONNECTION_STRING or EVENTHUB_NAME. Falling back to audit log only.")
            return

        try:
            self.producer = EventHubProducerClient.from_connection_string(
                conn_str=self.connection_string,
                eventhub_name=self.eventhub_name
            )
            logger.info("[EVENTHUB] Producer client initialized.")
        except Exception as e:
            logger.error(f"[EVENTHUB] Failed to initialize producer: {e}")
            self.producer = None

    async def close(self):
        """Closes the connection gracefully."""
        if self.producer:
            await self.producer.close()
            logger.info("[EVENTHUB] Producer client closed.")

    async def send_events(self, events: List[Dict[str, Any]]):
        """Sends a batch of events to Event Hub, with fallback to Audit Log."""
        if not events:
            return

        success = False
        if self.producer:
            try:
                event_data_batch = await self.producer.create_batch()
                for event in events:
                    if "server_timestamp" not in event:
                        event["server_timestamp"] = datetime.utcnow().isoformat() + "Z"
                        
                    event_data = EventData(json.dumps(event))
                    try:
                        event_data_batch.add(event_data)
                    except ValueError:
                        await self.producer.send_batch(event_data_batch)
                        event_data_batch = await self.producer.create_batch()
                        event_data_batch.add(event_data)
                
                if len(event_data_batch) > 0:
                    await self.producer.send_batch(event_data_batch)
                
                logger.info(f"[EVENTHUB] Successfully sent {len(events)} events.")
                success = True
                
            except Exception as e:
                logger.error(f"[EVENTHUB] Failed to send batch to Azure: {e}")
                
        if not success:
            self._write_to_audit_log(events)

    def _write_to_audit_log(self, events: List[Dict[str, Any]]):
        """Fallback: writes raw JSON to a local line-delimited file."""
        try:
            with open(self.audit_log_path, "a", encoding="utf-8") as f:
                for event in events:
                    if "server_timestamp" not in event:
                        event["server_timestamp"] = datetime.utcnow().isoformat() + "Z"
                    f.write(json.dumps(event) + "\n")
            logger.info(f"[EVENTHUB] Wrote {len(events)} events to audit log (Fallback).")
        except Exception as e:
            logger.critical(f"[EVENTHUB] CRITICAL: Failed to write to audit log! Data loss occurred: {e}")

streamer = EventStreamer()
