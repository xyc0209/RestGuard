package com.example.refactor.service;

import com.example.refactor.entity.request.BuildCompileRequest;
import com.example.refactor.entity.response.BuildCompileResponse;


public interface BuildCompileService {

    BuildCompileResponse compile(BuildCompileRequest request) throws Exception;
}
