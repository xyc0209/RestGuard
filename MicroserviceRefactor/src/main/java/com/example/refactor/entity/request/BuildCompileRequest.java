package com.example.refactor.entity.request;

import lombok.Data;


@Data
public class BuildCompileRequest {

    private String localProjectPath;

    private String gitUrl;

    private String checkoutRef;

    private String workspacePath;

    private String mavenExecutable;

    private String javaHome;

    private String mavenSearchStartPath;

    private Boolean forceClone;

    private Long timeoutSeconds;
}
