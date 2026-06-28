package com.example.refactor.controller;

import com.example.refactor.entity.request.CodePatchApplyRequest;
import com.example.refactor.entity.response.CodePatchApplyResponse;
import com.example.refactor.service.CodePatchService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;


@RestController
@RequestMapping("/code-patch")
public class CodePatchController {

    @Autowired
    private CodePatchService codePatchService;

    @PostMapping("/apply")
    public CodePatchApplyResponse apply(@RequestBody CodePatchApplyRequest request) throws Exception {
        return codePatchService.apply(request);
    }
}
