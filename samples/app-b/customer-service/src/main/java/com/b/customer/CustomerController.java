package com.b.customer;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;
import java.util.List;

@RestController
@RequestMapping("/api/customers")
public class CustomerController {

    private final CustomerService service;

    public CustomerController(CustomerService service) { this.service = service; }

    @GetMapping
    public List<CustomerDto> listCustomers(@RequestParam(required = false) String name,
                                           @RequestParam(required = false) String city,
                                           @RequestParam(required = false) String status) {
        return service.search(name, city, status);
    }

    @GetMapping("/{id}")
    public CustomerDto getCustomer(@PathVariable Long id) { return service.get(id); }

    @PutMapping("/{id}")
    public CustomerDto updateCustomer(@PathVariable Long id, @RequestBody CustomerDto dto) { return service.update(id, dto); }

    @PreAuthorize("hasRole('ADMIN')")
    @DeleteMapping("/{id}")
    public void deleteCustomer(@PathVariable Long id) { service.delete(id); }

    @PreAuthorize("hasRole('EXPORT')")
    @PostMapping("/export")
    public ExportJob exportCustomers(@RequestBody CustomerFilter filter) { return service.scheduleExport(filter); }

    @GetMapping("/{id}/history")
    public List<CustomerChange> customerHistory(@PathVariable Long id) { return service.history(id); }

    @GetMapping("/{id}/addresses")
    public List<CustomerAddressDto> customerAddresses(@PathVariable Long id) { return service.addresses(id); }
}
