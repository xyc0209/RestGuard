package com.example.refactor.controller;

import com.example.refactor.entity.request.BuildCompileRequest;
import com.example.refactor.entity.response.BuildCompileResponse;
import com.example.refactor.service.BuildCompileService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;


@RestController
@RequestMapping("/build")
public class BuildCompileController {

    @Autowired
    private BuildCompileService buildCompileService;

    @PostMapping("/compile")
    public BuildCompileResponse compile(@RequestBody BuildCompileRequest request) throws Exception {
        return buildCompileService.compile(request);
    }
}
