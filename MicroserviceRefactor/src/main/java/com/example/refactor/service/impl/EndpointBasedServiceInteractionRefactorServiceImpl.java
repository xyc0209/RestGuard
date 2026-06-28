package com.example.refactor.service.impl;

import com.example.refactor.service.EndpointBasedServiceInteractionRefactorService;
import com.example.refactor.utils.FileUtils;
import com.example.refactor.utils.JavaParserUtils;
import org.springframework.stereotype.Service;

import java.io.File;
import java.io.IOException;
import java.util.*;


@Service
public class EndpointBasedServiceInteractionRefactorServiceImpl implements EndpointBasedServiceInteractionRefactorService {

    @Override
    public void replaceEndpointHttpRequest(String microserviceSystemPath) throws IOException {
        Map<String, String> filePathToMicroserviceName = FileUtils.getFilePathToMicroserviceName(microserviceSystemPath);
        System.out.println(filePathToMicroserviceName);
        Map<String, String> filePathToMicroservicePort = FileUtils.getFilePathToMicroservicePort(microserviceSystemPath);
        System.out.println(filePathToMicroservicePort);
        Map<String, String> urlToMicroserviceName = new LinkedHashMap<>();
        for (String filePath: filePathToMicroserviceName.keySet()) {
            List<String> javaFiles = FileUtils.getJavaFiles(filePath);
            List<String> urls = new LinkedList<>();
            for (String javaFile: javaFiles) {
                Map<String, String> methodToApi = JavaParserUtils.getMethodToApi(new File(javaFile));
                for (String url: methodToApi.values()) {
                    urls.add(filePathToMicroservicePort.get(filePath) + url);
                }
            }
            for (String url: urls) {
                if (!url.isEmpty()) {
                    urlToMicroserviceName.put(url, filePathToMicroserviceName.get(filePath));
                }
            }
        }
        System.out.println(urlToMicroserviceName);
        for (String url: urlToMicroserviceName.keySet()) {
            String microserviceName = urlToMicroserviceName.get(url);
            for (String filePath: filePathToMicroserviceName.keySet()) {
                List<String> javaFiles = FileUtils.getJavaFiles(filePath);
                for (String javaFile : javaFiles) {
                    JavaParserUtils.restTemplateUrlReplacer(javaFile, microserviceName, Collections.singletonList(url));
                }
            }
        }
    }
}
