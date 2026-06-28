package com.example.refactor.service;

import com.example.refactor.entity.request.CodePatchApplyRequest;
import com.example.refactor.entity.response.CodePatchApplyResponse;

public interface CodePatchService {

    CodePatchApplyResponse apply(CodePatchApplyRequest request) throws Exception;
}
