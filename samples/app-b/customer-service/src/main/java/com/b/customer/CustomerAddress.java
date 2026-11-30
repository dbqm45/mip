package com.b.customer;

import jakarta.persistence.*;

@Entity
@Table(name = "CUSTOMER_ADDRESS")
public class CustomerAddress {
    @Id Long id;
    Long customerId;
    String street;
    String city;
    String zip;
}
