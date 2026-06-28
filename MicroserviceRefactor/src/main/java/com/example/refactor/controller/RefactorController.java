package com.example.refactor.controller;

import org.springframework.http.HttpMethod;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestTemplate;


@RestController
@RequestMapping("/refactor")
public class RefactorController {

    private final String URL = "http://localhost:8080/";

    @RequestMapping(value = "/")
    public void get() {
    }

    @GetMapping(value = "/hello", path = "/hello")
    public void hello() {
    }

    @GetMapping("/hi")
    public void hi() {
    }

    @GetMapping
    public void index() {
        RestTemplate restTemplate = new RestTemplate();
        restTemplate.exchange("https://localhost:8080/" + "refactor" + "/hi", HttpMethod.GET, null, String.class);
        restTemplate.exchange("https://localhost:8080/" + "refactor/hello", HttpMethod.GET, null, String.class);
        restTemplate.exchange("https://localhost:8080/refactor", HttpMethod.GET, null, String.class);
        String url = "http://localhost:8080/refactor";
        restTemplate.getForObject(url, String.class);
        restTemplate.getForObject(url + "/hi", String.class);
        String s;
        s = url + "/hi";
        restTemplate.getForObject(s, String.class);
        restTemplate.getForObject(URL + s, String.class);
    }
}
