package com.example.refactor.service.impl;

import com.example.refactor.base.enumeration.TemplateFile;
import com.example.refactor.config.DependenciesConfig;
import com.example.refactor.entity.SystemMavenInfo;
import com.example.refactor.service.UnnecessarySettingsRefactorService;
import com.example.refactor.utils.*;
import com.example.refactor.utils.*;
import org.codehaus.plexus.util.xml.pull.XmlPullParserException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.yaml.snakeyaml.Yaml;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.*;


@Service
public class UnnecessarySettingsRefactorServiceImpl implements UnnecessarySettingsRefactorService {

    @Autowired
    private DependenciesConfig dependenciesConfig;

    @Override
    public void addConfigCenter(String microserviceSystemPath, String discovery) throws XmlPullParserException, IOException {
        SystemMavenInfo systemMavenInfo = MavenParserUtils.getSystemMavenInfo(microserviceSystemPath);
        Map<String, String> filePathToMicroserviceName = FileUtils.getFilePathToMicroserviceName(microserviceSystemPath);
        // 增加模块
        SpringBootProjectDownloaderUtils.downloadProject("config-server", "java", systemMavenInfo.getSpringBootVersion(), systemMavenInfo.getGroupId(), "config-server", systemMavenInfo.getGroupId() + "." + "configserver", systemMavenInfo.getJavaVersion(), Collections.singletonList("web"), microserviceSystemPath);
        String parentPomXml = new File(microserviceSystemPath + "/pom.xml").getAbsolutePath();
        MavenParserUtils.addModule(parentPomXml, "config-server");
        // 创建本地配置文件文件夹
        String shared = FileUtils.createDirectory(microserviceSystemPath + "/config-server/src/main/resources/shared");
        // 配置父项目
        String configServerPomXml = new File(microserviceSystemPath + "/config-server/pom.xml").getAbsolutePath();
        if (new File(parentPomXml).exists()) {
            MavenParserUtils.setParent(configServerPomXml, systemMavenInfo.getGroupId(), systemMavenInfo.getArtifactId(), systemMavenInfo.getVersion());
        }
        String configServerYamlPath = new File(microserviceSystemPath + "/config-server/src/main/resources/application.properties").getAbsolutePath();
        FileUtils.deleteFile(configServerYamlPath);
        configServerYamlPath = FileUtils.createFile(new File(microserviceSystemPath + "/config-server/src/main/resources/application.yaml").getAbsolutePath());
        YamlAndPropertiesParserUtils.updateApplicationYaml(configServerYamlPath, TemplateFile.CONFIG_SERVER);
        // 添加注解
        MavenParserUtils.addMavenDependencies(configServerPomXml, dependenciesConfig.getConfigServer());
        String applicationJavaPath = new File(microserviceSystemPath + "/config-server/src/main/java/" + systemMavenInfo.getGroupId().replace('.', '/') + "/configserver" + "/ConfigServerApplication.java").getAbsolutePath();
        JavaParserUtils.addAnnotation(applicationJavaPath, "@EnableConfigServer", "org.springframework.cloud.config.server.EnableConfigServer");
        // 添加 Config client 依赖
        List<String> pomXmlPaths = FileUtils.getPomXmlPaths(microserviceSystemPath);
        for (String pomXmlPath : pomXmlPaths) {
            if (!pomXmlPath.equals(parentPomXml) && !pomXmlPath.equals(configServerPomXml)) {
                MavenParserUtils.addMavenDependencies(pomXmlPath, dependenciesConfig.getConfigClient());
                MavenParserUtils.addMavenDependencies(pomXmlPath, dependenciesConfig.getBootstrap());
            }
        }
        if ("eureka".equals(discovery)) {
            MavenParserUtils.addMavenDependencies(configServerPomXml, dependenciesConfig.getEurekaClient());
        } else if ("nacos".equals(discovery)) {
            MavenParserUtils.addMavenDependencies(configServerPomXml, dependenciesConfig.getNacos());
        }
        for (String filePath : filePathToMicroserviceName.keySet()) {
            String microserviceName = filePathToMicroserviceName.get(filePath);
            if (filePath.contains("eureka"))
                continue;
            // 创建 bootstrap.yml 文件
            String bootstrapYamlPath = FileUtils.createFile(filePath + "/src/main/resources/bootstrap.yml");
            if (bootstrapYamlPath != null) {
                YamlAndPropertiesParserUtils.updateApplicationYaml(bootstrapYamlPath, getConfigClient(microserviceName));
                YamlAndPropertiesParserUtils.updateApplicationYaml(bootstrapYamlPath, TemplateFile.CONFIG_CLIENT);
                String sharedYamlPath = FileUtils.createFile(shared + "/" + microserviceName + "-dev.yml");
                if (sharedYamlPath != null) {
                    Map<String, Object> configurations = getConfigurations(filePath);
                    YamlAndPropertiesParserUtils.updateApplicationYaml(sharedYamlPath, configurations);
                }
            }
        }
    }

    private Map<String, Object> getConfigClient(String microserviceName) {
        Map<String, Object> config = new LinkedHashMap<>();
        config.put("name", microserviceName);
        Map<String, Object> cloud = new LinkedHashMap<>();
        cloud.put("config", config);
        Map<String, Object> spring = new LinkedHashMap<>();
        spring.put("cloud", cloud);
        Map<String, Object> yaml = new LinkedHashMap<>();
        yaml.put("spring", spring);
        return yaml;
    }

    private Map<String, Object> getConfigurations(String microservicePath) throws IOException {
        Map<String, Object> configurations = new LinkedHashMap<>();
        Yaml yamlReader = new Yaml();
        List<String> applicationYamlAndProperties = FileUtils.getApplicationYamlOrPropertiesPaths(microservicePath);
        for (String applicationYamlAndProperty: applicationYamlAndProperties) {
            if (applicationYamlAndProperty.endsWith("yml") || applicationYamlAndProperty.endsWith("yaml")) {
                Iterable<Object> objects = yamlReader.loadAll(Files.newInputStream(Paths.get(applicationYamlAndProperty)));
                for (Object o: objects) {
                    YamlAndPropertiesParserUtils.resolveYaml(new Stack<>(), configurations, (Map<String, Object>) o);
                }
            } else if (applicationYamlAndProperty.endsWith("properties")) {
                YamlAndPropertiesParserUtils.resolveProperties(applicationYamlAndProperty, configurations);
            }
        }
        return configurations;
    }
}
