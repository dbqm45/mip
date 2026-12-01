import { Kafka } from 'kafkajs';

const producer = new Kafka({ clientId: 'communication' }).producer();

export async function publish(event: unknown) {
  await producer.send({ topic: 'message-events', messages: [{ value: JSON.stringify(event) }] });
}
