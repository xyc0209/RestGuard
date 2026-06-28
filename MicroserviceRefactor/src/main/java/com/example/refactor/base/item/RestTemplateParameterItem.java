package com.example.refactor.base.item;

import lombok.Data;

import java.util.LinkedHashMap;
import java.util.LinkedList;
import java.util.List;
import java.util.Map;


@Data
public class RestTemplateParameterItem {
    private String microserviceName;
    private List<String> urls;
    private Map<String, StringVariableItem> variableNameAndValues;

    public RestTemplateParameterItem() {
        this.urls = new LinkedList<>();
        this.variableNameAndValues = new LinkedHashMap<>();
    }

    public RestTemplateParameterItem(String microserviceName, List<String> urls, Map<String, StringVariableItem> variableNameAndValues) {
        this.microserviceName = microserviceName;
        this.urls = urls;
        this.variableNameAndValues = variableNameAndValues;
    }
}
