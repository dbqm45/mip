package com.b.billing;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;
import java.util.List;

@RestController
@RequestMapping("/api/invoices")
public class InvoiceController {

    private final InvoiceService service;

    public InvoiceController(InvoiceService service) { this.service = service; }

    @GetMapping
    public List<InvoiceDto> listInvoices(@RequestParam(required = false) String customerId,
                                         @RequestParam(required = false) String period) {
        return service.find(customerId, period);
    }

    @GetMapping("/{id}")
    public InvoiceDto getInvoice(@PathVariable Long id) { return service.get(id); }

    @PreAuthorize("hasRole('BILLING')")
    @PostMapping("/{id}/pdf")
    public PdfLink renderInvoicePdf(@PathVariable Long id) { return service.renderPdf(id); }
}
