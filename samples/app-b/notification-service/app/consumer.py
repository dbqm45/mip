from kafka import KafkaConsumer

# consumes domain events and turns them into e-mails / SMS
consumer = KafkaConsumer(topic="notification-events", group_id="notification-service")
