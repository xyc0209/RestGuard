package com.example.refactor;

import com.example.refactor.config.DependenciesConfig;
import com.example.refactor.config.TemplatesConfig;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.EnableConfigurationProperties;

@SpringBootApplication
@EnableConfigurationProperties({TemplatesConfig.class, DependenciesConfig.class})
public class MicroserviceRefactorApplication {

    public static void main(String[] args) {
        SpringApplication.run(MicroserviceRefactorApplication.class, args);
    }

}
