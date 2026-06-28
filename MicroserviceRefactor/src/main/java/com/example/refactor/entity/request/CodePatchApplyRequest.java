package com.example.refactor.entity.request;

import com.example.refactor.base.enumeration.CodePatchType;
import com.example.refactor.entity.PatchApplyOptions;
import lombok.Data;

import java.util.List;


@Data
public class CodePatchApplyRequest {

    private String projectPath;

    private CodePatchType type;

    private String code;

    private List<String> targetFiles;

    private PatchApplyOptions options;
}
