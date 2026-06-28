package com.example.refactor.utils;

import com.example.refactor.base.enumeration.TemplateFile;
import com.example.refactor.config.DependenciesConfig;
import com.example.refactor.config.TemplatesConfig;
import com.example.refactor.config.helper.ConfigHelper;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;

import java.io.IOException;


@SpringBootTest
public class FileUtilsTest {

    @Autowired
    private DependenciesConfig dependenciesConfig;

    private static final TemplatesConfig templatesConfig = ConfigHelper.getTemplatesConfig();

    @Test
    void testDeleteFilesByPattern() throws IOException {
        FileUtils.deleteFilesByPattern("D:/test", "demos");
    }

    @Test
    void testUpdateApplicationYamlOrProperties() throws IOException {
        // FileUtils.updateApplicationYamlOrProperties("F:/Java/SpringCloudStudy/eureka-server/src/main/resources/application.yml", "eureka");
    }

    @Test
    void test() throws IOException {
        // System.out.println(templatesConfig);
        // System.out.println(dependenciesConfig);
        System.out.println(FileUtils.getServices("F:/Java/SpringCloudStudy"));
    }

    @Test
    void testResolveYaml() throws IOException {
        System.out.println(YamlAndPropertiesParserUtils.resolveSpecifiedTemplateYaml(TemplateFile.CONFIG_CLIENT));
    }
}
