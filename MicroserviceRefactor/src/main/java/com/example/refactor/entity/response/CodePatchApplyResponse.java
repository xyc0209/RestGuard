package com.example.refactor.entity.response;

import com.example.refactor.base.enumeration.CodePatchType;
import lombok.Data;

import java.util.List;


@Data
public class CodePatchApplyResponse {

    private boolean success;

    private String projectPath;

    private CodePatchType type;

    private boolean dryRun;

    private int appliedCount;

    private int failedCount;

    private List<CodePatchFileResult> fileResults;

    private BuildCompileResponse compileResult;
}
