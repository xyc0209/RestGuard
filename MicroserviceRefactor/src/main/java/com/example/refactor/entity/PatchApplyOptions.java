package com.example.refactor.entity;

import lombok.Data;


@Data
public class PatchApplyOptions {

    private Boolean dryRun;

    private Boolean backupOriginalFile;

    private Boolean compileAfterApply;

    private Long timeoutSeconds;

    private String mavenExecutable;

    private String javaHome;
}
