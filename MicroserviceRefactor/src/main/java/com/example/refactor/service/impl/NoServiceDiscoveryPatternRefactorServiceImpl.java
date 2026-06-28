package com.example.refactor.service.impl;

import com.example.refactor.config.DependenciesConfig;
import com.example.refactor.entity.SystemMavenInfo;
import com.example.refactor.service.NoServiceDiscoveryPatternRefactorService;
import com.example.refactor.utils.FileUtils;
import com.example.refactor.utils.JavaParserUtils;
import com.example.refactor.utils.MavenParserUtils;
import com.example.refactor.utils.SpringBootProjectDownloaderUtils;
import org.codehaus.plexus.util.xml.pull.XmlPullParserException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.io.File;
import java.io.IOException;
import java.util.Collections;


@Service
public class NoServiceDiscoveryPatternRefactorServiceImpl implements NoServiceDiscoveryPatternRefactorService {

    @Autowired
    private DependenciesConfig dependenciesConfig;

    @Override
    public void addServiceDiscovery(String microserviceSystemPath, String discovery) throws IOException, XmlPullParserException {
        // 系统 pom 文件路径
        String parentPomXml = new File(microserviceSystemPath + "/pom.xml").getAbsolutePath();
        // 检测是否添加 Spring Cloud 依赖
        if (!MavenParserUtils.hasSpringCloud(parentPomXml)) {
            MavenParserUtils.addMavenDependencies(parentPomXml, dependenciesConfig.getSpringCloud());
        }
        // 获取系统 pom 信息
        SystemMavenInfo systemMavenInfo = MavenParserUtils.getSystemMavenInfo(microserviceSystemPath);
        if ("eureka".equals(discovery)) {
            // 获取 Eureka 服务端模板
            System.out.println(systemMavenInfo);
            SpringBootProjectDownloaderUtils.downloadProject("eureka-server",
                    "java", systemMavenInfo.getSpringBootVersion(), systemMavenInfo.getGroupId(),
                    "eureka-server", systemMavenInfo.getGroupId() + "." + "eurekaserver",
                    systemMavenInfo.getJavaVersion(), Collections.singletonList("web"), microserviceSystemPath);
            MavenParserUtils.addModule(parentPomXml, "eureka-server");
            String eurekaServerPomXml = new File(microserviceSystemPath + "/eureka-server/pom.xml").getAbsolutePath();
            // 添加客户端依赖
            MavenParserUtils.addMavenDependencies(eurekaServerPomXml, dependenciesConfig.getEurekaServer());
            // 指定父 pom 信息
            if (new File(parentPomXml).exists()) {
                MavenParserUtils.setParent(eurekaServerPomXml, systemMavenInfo.getGroupId(), systemMavenInfo.getArtifactId(), systemMavenInfo.getVersion());
            }
            // 启动类添加注解
            String applicationJavaPath = new File(microserviceSystemPath + "/eureka-server/src/main/java/" + systemMavenInfo.getGroupId().replace('.', '/') + "/eurekaserver" + "/EurekaServerApplication.java").getAbsolutePath();
            JavaParserUtils.addAnnotation(applicationJavaPath, "@EnableEurekaServer", "org.springframework.cloud.netflix.eureka.server.EnableEurekaServer");
            // 服务端配置
            String eurekaServerYamlPath = new File(microserviceSystemPath + "/eureka-server/src/main/resources/application.properties").getAbsolutePath();
            FileUtils.updateApplicationYamlOrProperties(eurekaServerYamlPath, discovery, 1);
            // 为其它模块添加 Eureka 客户端依赖和配置
            FileUtils.getPomXmlPaths(microserviceSystemPath).forEach(pomXmlPath -> {
                String _pomXmlPath = pomXmlPath.replace("\\", "/");
                if ((!pomXmlPath.equals(parentPomXml) && !pomXmlPath.equals(eurekaServerPomXml))
                        || (!_pomXmlPath.equals(parentPomXml) && !_pomXmlPath.equals(eurekaServerPomXml))) { // 排除父 pom 和 Eureka 服务端 pom
                    try {
                        MavenParserUtils.addMavenDependencies(pomXmlPath, dependenciesConfig.getEurekaClient());
                    } catch (IOException | XmlPullParserException e) {
                        throw new RuntimeException(e);
                    }
                }
            });
            FileUtils.getApplicationYamlOrPropertiesPaths(microserviceSystemPath).forEach(applicationYamlOrPropertiesPath -> {
                try {
                    if (!applicationYamlOrPropertiesPath.contains("eureka-server")) { // 排除 Eureka 服务端配置
                        FileUtils.updateApplicationYamlOrProperties(applicationYamlOrPropertiesPath, discovery, 0);
                    }
                } catch (IOException e) {
                    throw new RuntimeException(e);
                }
            });
        } else if ("nacos".equals(discovery)) {
            // 父 pom 添加 Spring Cloud Alibaba 依赖
            MavenParserUtils.addMavenDependencies(parentPomXml, dependenciesConfig.getSpringCloudAlibaba());
            // 其余模块添加 nacos 依赖
            FileUtils.getPomXmlPaths(microserviceSystemPath).forEach(pomXmlPath -> {
                if (!pomXmlPath.equals(parentPomXml)) {
                    try {
                        MavenParserUtils.addMavenDependencies(pomXmlPath, dependenciesConfig.getNacos());
                    } catch (IOException | XmlPullParserException e) {
                        throw new RuntimeException(e);
                    }
                }
            });
            // 其余模块更新 nacos 配置
            FileUtils.getApplicationYamlOrPropertiesPaths(microserviceSystemPath).forEach(applicationYamlOrPropertiesPath -> {
                try {
                    FileUtils.updateApplicationYamlOrProperties(applicationYamlOrPropertiesPath, discovery, 0);
                } catch (IOException e) {
                    throw new RuntimeException(e);
                }
            });
        }
    }
}
