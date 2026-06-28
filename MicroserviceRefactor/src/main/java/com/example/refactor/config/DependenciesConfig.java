package com.example.refactor.config;

import lombok.Data;
import org.apache.maven.model.Dependency;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

import javax.annotation.PostConstruct;


@Data
@Component
@ConfigurationProperties(prefix = "refactor.dependencies")
public class DependenciesConfig {
    Dependency eurekaServer;
    Dependency eurekaClient;
    Dependency springCloud;
    Dependency springCloudAlibaba;
    Dependency nacos;
    Dependency configServer;
    Dependency configClient;
    Dependency bootstrap;
    Dependency gateway;
}
