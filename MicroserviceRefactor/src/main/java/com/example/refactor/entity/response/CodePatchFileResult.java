package com.example.refactor.entity.response;

import lombok.Data;

import java.util.List;


@Data
public class CodePatchFileResult {

    private String className;

    private String targetFile;

    private String backupFile;

    private boolean success;

    private List<String> actions;

    private String message;
}
