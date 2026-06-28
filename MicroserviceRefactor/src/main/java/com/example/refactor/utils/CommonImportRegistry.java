package com.example.refactor.utils;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;


public class CommonImportRegistry {

    private static final Map<String, String> COMMON_IMPORTS = createCommonImports();

    private CommonImportRegistry() {
    }

    public static Optional<String> findImport(String simpleName) {
        return Optional.ofNullable(COMMON_IMPORTS.get(simpleName));
    }

    private static Map<String, String> createCommonImports() {
        Map<String, String> imports = new LinkedHashMap<>();

        imports.put("Autowired", "org.springframework.beans.factory.annotation.Autowired");
        imports.put("Qualifier", "org.springframework.beans.factory.annotation.Qualifier");
        imports.put("Value", "org.springframework.beans.factory.annotation.Value");

        imports.put("Component", "org.springframework.stereotype.Component");
        imports.put("Controller", "org.springframework.stereotype.Controller");
        imports.put("Repository", "org.springframework.stereotype.Repository");
        imports.put("Service", "org.springframework.stereotype.Service");

        imports.put("RestController", "org.springframework.web.bind.annotation.RestController");
        imports.put("RequestMapping", "org.springframework.web.bind.annotation.RequestMapping");
        imports.put("GetMapping", "org.springframework.web.bind.annotation.GetMapping");
        imports.put("PostMapping", "org.springframework.web.bind.annotation.PostMapping");
        imports.put("PutMapping", "org.springframework.web.bind.annotation.PutMapping");
        imports.put("DeleteMapping", "org.springframework.web.bind.annotation.DeleteMapping");
        imports.put("PatchMapping", "org.springframework.web.bind.annotation.PatchMapping");
        imports.put("RequestBody", "org.springframework.web.bind.annotation.RequestBody");
        imports.put("RequestParam", "org.springframework.web.bind.annotation.RequestParam");
        imports.put("PathVariable", "org.springframework.web.bind.annotation.PathVariable");
        imports.put("RequestHeader", "org.springframework.web.bind.annotation.RequestHeader");
        imports.put("CookieValue", "org.springframework.web.bind.annotation.CookieValue");
        imports.put("ModelAttribute", "org.springframework.web.bind.annotation.ModelAttribute");
        imports.put("ResponseBody", "org.springframework.web.bind.annotation.ResponseBody");
        imports.put("ResponseStatus", "org.springframework.web.bind.annotation.ResponseStatus");
        imports.put("CrossOrigin", "org.springframework.web.bind.annotation.CrossOrigin");

        imports.put("ResponseEntity", "org.springframework.http.ResponseEntity");
        imports.put("HttpStatus", "org.springframework.http.HttpStatus");
        imports.put("HttpHeaders", "org.springframework.http.HttpHeaders");
        imports.put("MediaType", "org.springframework.http.MediaType");
        imports.put("HttpEntity", "org.springframework.http.HttpEntity");
        imports.put("RequestEntity", "org.springframework.http.RequestEntity");
        imports.put("HttpMethod", "org.springframework.http.HttpMethod");

        imports.put("RestTemplate", "org.springframework.web.client.RestTemplate");
        imports.put("MultipartFile", "org.springframework.web.multipart.MultipartFile");
        imports.put("ServletRequest", "javax.servlet.ServletRequest");
        imports.put("ServletResponse", "javax.servlet.ServletResponse");
        imports.put("HttpServletRequest", "javax.servlet.http.HttpServletRequest");
        imports.put("HttpServletResponse", "javax.servlet.http.HttpServletResponse");

        imports.put("Transactional", "org.springframework.transaction.annotation.Transactional");
        imports.put("Validated", "org.springframework.validation.annotation.Validated");

        imports.put("Api", "io.swagger.annotations.Api");
        imports.put("ApiOperation", "io.swagger.annotations.ApiOperation");
        imports.put("ApiParam", "io.swagger.annotations.ApiParam");
        imports.put("ApiModel", "io.swagger.annotations.ApiModel");
        imports.put("ApiModelProperty", "io.swagger.annotations.ApiModelProperty");
        imports.put("Operation", "io.swagger.v3.oas.annotations.Operation");
        imports.put("Parameter", "io.swagger.v3.oas.annotations.Parameter");

        imports.put("Data", "lombok.Data");
        imports.put("Getter", "lombok.Getter");
        imports.put("Setter", "lombok.Setter");
        imports.put("Builder", "lombok.Builder");
        imports.put("NoArgsConstructor", "lombok.NoArgsConstructor");
        imports.put("AllArgsConstructor", "lombok.AllArgsConstructor");
        imports.put("RequiredArgsConstructor", "lombok.RequiredArgsConstructor");
        imports.put("Slf4j", "lombok.extern.slf4j.Slf4j");

        imports.put("IPage", "com.baomidou.mybatisplus.core.metadata.IPage");
        imports.put("Page", "com.baomidou.mybatisplus.extension.plugins.pagination.Page");
        imports.put("ServiceImpl", "com.baomidou.mybatisplus.extension.service.impl.ServiceImpl");

        imports.put("Serializable", "java.io.Serializable");
        imports.put("BigDecimal", "java.math.BigDecimal");

        return Collections.unmodifiableMap(imports);
    }
}
