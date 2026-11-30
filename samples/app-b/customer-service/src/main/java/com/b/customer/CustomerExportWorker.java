package com.b.customer;

import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.stereotype.Component;

@Component
public class CustomerExportWorker {

    @RabbitListener(queues = "customer-export-queue")
    public void handleExport(ExportJob job) {
        // generate CSV in chunks, upload, notify user
    }
}
