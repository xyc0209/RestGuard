package com.example.refactor.service.impl;

import com.example.refactor.base.enumeration.TemplateFile;
import com.example.refactor.config.DependenciesConfig;
import com.example.refactor.config.GatewayConfig;
import com.example.refactor.entity.SystemMavenInfo;
import com.example.refactor.service.NoApiGatewayRefactorService;
import com.example.refactor.utils.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.io.File;
import java.util.*;
import java.util.stream.Collectors;


@Service
public class NoApiGatewayRefactorServiceImpl implements NoApiGatewayRefactorService {

    @Autowired
    private DependenciesConfig dependenciesConfig;

    @Override
    public void addApiGateway(String microserviceSystemPath, String discovery) throws Exception {
        SystemMavenInfo systemMavenInfo = MavenParserUtils.getSystemMavenInfo(microserviceSystemPath);
        Map<String, String> filePathToMicroserviceName = FileUtils.getFilePathToMicroserviceName(microserviceSystemPath);
        System.out.println(filePathToMicroserviceName);
        SpringBootProjectDownloaderUtils.downloadProject("gateway", "java", systemMavenInfo.getSpringBootVersion(), systemMavenInfo.getGroupId(), "gateway", systemMavenInfo.getGroupId() + "." + "gateway", systemMavenInfo.getJavaVersion(), Collections.emptyList(), microserviceSystemPath);
        String parentPomXml = new File(microserviceSystemPath + "/pom.xml").getAbsolutePath();
        MavenParserUtils.addModule(parentPomXml, "gateway");
        String gatewayPomXml = new File(microserviceSystemPath + "/gateway/pom.xml").getAbsolutePath();
        if (new File(parentPomXml).exists()) {
            MavenParserUtils.setParent(gatewayPomXml, systemMavenInfo.getGroupId(), systemMavenInfo.getArtifactId(), systemMavenInfo.getVersion());
        }
        FileUtils.createDirectory(microserviceSystemPath + "/gateway/src/main/resources");
        String gatewayYamlPath = FileUtils.createFile(microserviceSystemPath + "/gateway/src/main/resources/application.yml");
        MavenParserUtils.addMavenDependencies(gatewayPomXml, dependenciesConfig.getGateway());
        FileUtils.updateApplicationYamlOrProperties(gatewayYamlPath, TemplateFile.GATEWAY);
        if ("eureka".equals(discovery)) {
            MavenParserUtils.addMavenDependencies(gatewayPomXml, dependenciesConfig.getEurekaClient());
        } else if ("nacos".equals(discovery)) {
            MavenParserUtils.addMavenDependencies(gatewayPomXml, dependenciesConfig.getNacos());
        }
        Map<String, Set<String>> microserviceNameToPreUrls = new LinkedHashMap<>();
        for (String filePath: filePathToMicroserviceName.keySet()) {
            String microserviceName = filePathToMicroserviceName.get(filePath);
            List<String> javaFiles = FileUtils.getJavaFiles(filePath);
            Set<String> preUrls = new LinkedHashSet<>();
            for (String javaFile: javaFiles) {
                if (!JavaParserUtils.isController(new File(javaFile)))
                    continue;
                Map<String, String> urls = JavaParserUtils.getMethodToApi(new File(javaFile));
                System.out.println(urls);
                for (String url: urls.values()) {
                    if (url.length() > 1 && !url.startsWith("/{")) {
                        int second = url.indexOf('/', 1);
                        String preUrl = second == -1 ? url : url.substring(0, second);
                        preUrls.add(preUrl);
                    }
                }

            }
            if (!preUrls.isEmpty())
                microserviceNameToPreUrls.put(microserviceName, preUrls);
        }
        Map<String, Object> springCloudGateway = getSpringCloudGateway(microserviceNameToPreUrls);
        YamlAndPropertiesParserUtils.updateApplicationYaml(gatewayYamlPath, YamlAndPropertiesParserUtils.removeCustomClasses(springCloudGateway, GatewayConfig.class));
    }

    private Map<String, Object> getSpringCloudGateway(Map<String, Set<String>> microserviceNameToPreUrls) throws Exception {
        Map<String, Object> springCloudGateway = new LinkedHashMap<>();
        List<GatewayConfig> routes = new LinkedList<>();
        for (String microserviceName: microserviceNameToPreUrls.keySet()) {
            Set<String> preUrls = microserviceNameToPreUrls.get(microserviceName);
            String paths = preUrls.stream().map(preUrl -> preUrl + "/**").collect(Collectors.joining(","));
            GatewayConfig gatewayConfig = new GatewayConfig(microserviceName, "lb://" + microserviceName, Arrays.asList("Path=" + paths));
            routes.add(gatewayConfig);
        }
        springCloudGateway.put("routes", routes);
        Map<String, Object> springCloud = new LinkedHashMap<>();
        springCloud.put("gateway", springCloudGateway);
        Map<String, Object> spring = new LinkedHashMap<>();
        spring.put("cloud", springCloud);
        Map<String, Object> yaml = new LinkedHashMap<>();
        yaml.put("spring", spring);
        return yaml;
    }
}
