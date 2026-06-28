package com.example.refactor.utils;

import org.apache.maven.model.Dependency;
import org.codehaus.plexus.util.xml.pull.XmlPullParserException;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;

import java.io.IOException;


@SpringBootTest
public class MavenParserTest {

    @Test
    void testAddMavenDependencies() throws XmlPullParserException, IOException {
        String mavenPath = "F:/Java/SpringCloudStudy/eureka-server/pom.xml";
        Dependency dependency = new Dependency();
        dependency.setGroupId("org.springframework.cloud");
        dependency.setArtifactId("spring-cloud-starter-netflix-eureka-server");
        MavenParserUtils.addMavenDependencies(mavenPath, dependency);
    }

    @Test
    void testAddMavenDependencies2() throws XmlPullParserException, IOException {
        String[] mavenPaths = {"F:/Java/SpringCloudStudy/user-service/pom.xml",
                "F:/Java/SpringCloudStudy/book-service/pom.xml",
                "F:/Java/SpringCloudStudy/borrow-service/pom.xml"};
        Dependency dependency = new Dependency();
        dependency.setGroupId("org.springframework.cloud");
        dependency.setArtifactId("spring-cloud-starter-netflix-eureka-client");
        for (String mavenPath : mavenPaths) {
            MavenParserUtils.addMavenDependencies(mavenPath, dependency);
        }
    }

}
