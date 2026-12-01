package com.b.billing;

import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

@Component
public class InvoiceScheduler {

    @Scheduled(cron = "0 0 1 * *")
    public void issueMonthlyInvoices() {
        // issue invoices for the previous month and e-mail them to customers
    }
}
