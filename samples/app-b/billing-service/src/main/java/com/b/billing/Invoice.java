package com.b.billing;

import jakarta.persistence.*;

@Entity
@Table(name = "INVOICE")
public class Invoice {
    @Id Long id;
    Long customerId;
    String period;
    java.math.BigDecimal total;
    String status;
}
