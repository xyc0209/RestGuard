package com.example.refactor.entity.response;

import lombok.Data;

import java.util.List;


@Data
public class BuildCompileResponse {

    private String source;

    private String projectPath;

    private String mavenProjectPath;

    private List<String> command;

    private boolean success;

    private int exitCode;

    private long durationMillis;

    private String output;

    private String message;
}
