package com.example.refactor.config;

import lombok.Data;

import java.util.LinkedHashMap;
import java.util.LinkedList;
import java.util.List;


@Data
public class GatewayConfig {
    private String id;
    private String uri;
    private List<String> predicates;

    public GatewayConfig() {
        this.predicates = new LinkedList<>();
    }

    public GatewayConfig(String id, String uri, List<String> predicates) {
        this.id = id;
        this.uri = uri;
        this.predicates = predicates;
    }
}
