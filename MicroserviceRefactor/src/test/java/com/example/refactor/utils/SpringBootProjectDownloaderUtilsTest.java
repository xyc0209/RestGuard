package com.example.refactor.utils;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;


@SpringBootTest
public class SpringBootProjectDownloaderUtilsTest {

    @Test
    void testDownloadProject() throws IOException {
        List<String> dependencies = new ArrayList<>();
        dependencies.add("web");
        SpringBootProjectDownloaderUtils.downloadProject("test", "java", "2.6.13", "com.hitwh", "test", "com.hitwh", "1.8", dependencies, "D:/");
    }

    @Test
    void testUnzipProject() throws IOException {
        // SpringBootProjectDownloaderUtils.unzipProject(new File("F:/Java/MicroserviceRefactor/test.zip"), "D:/");
    }
}
