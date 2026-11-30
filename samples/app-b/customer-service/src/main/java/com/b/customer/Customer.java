package com.b.customer;

import jakarta.persistence.*;

@Entity
@Table(name = "CUSTOMER")
public class Customer {
    @Id Long id;
    String name;
    String email;
    String status;
}
