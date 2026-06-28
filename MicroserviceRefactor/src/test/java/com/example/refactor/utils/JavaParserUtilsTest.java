package com.example.refactor.utils;

import com.github.javaparser.StaticJavaParser;
import com.example.refactor.base.item.UrlItem;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.util.LinkedList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;


@SpringBootTest
public class JavaParserUtilsTest {

    @Test
    void testAddAnnotation() throws IOException {
        JavaParserUtils.addAnnotation("F:\\Java\\SpringCloudStudy\\eureka-server\\src\\main\\java\\com\\hitwh\\eurekaserver\\EurekaServerApplication.java", "@EnableEurekaServer", "org.springframework.cloud.netflix.eureka.server.EnableEurekaServer");
    }

    @Test
    void testGetPackageName() throws FileNotFoundException {
        String javaFile = "F:\\Java\\MicroserviceRefactor\\src\\main\\java\\com\\hitwh\\refactor\\utils\\FileUtils.java";
        String packageName = JavaParserUtils.getPackageName(new File(javaFile));
        String fullQualifiedName = JavaParserUtils.getFullQualifiedName(new File(javaFile));
        System.out.println(packageName + "\n" + fullQualifiedName);
    }

    @Test
    void testMethodVisitor() throws FileNotFoundException {
        String javaFile = "C:\\Users\\Lenovo\\Desktop\\RefactorController.java";
        UrlItem urlItem = new UrlItem();
        urlItem.setFullQualifiedName(JavaParserUtils.getFullQualifiedName(new File(javaFile)));
        new JavaParserUtils.ClassAnnotationVisitor().visit(StaticJavaParser.parse(new File(javaFile)), urlItem);
        new JavaParserUtils.MethodAnnotationVisitor().visit(StaticJavaParser.parse(new File(javaFile)), urlItem);
        System.out.println(urlItem);
    }

    @Test
    void testRestTemplateUrlReplacer() throws IOException {
        String[] javaFiles = {"C:\\Users\\Lenovo\\Desktop\\RefactorController1.java",
                "C:\\Users\\Lenovo\\Desktop\\RefactorController2.java"};
        List<String> urls = new LinkedList<>();
        urls.add("8080/refactor");
        for (String javaFile : javaFiles) {
            System.out.println("--------------------------------");
            JavaParserUtils.restTemplateUrlReplacer(javaFile, "refactor-service", urls);
        }
    }

    @Test
    void testRegex() {
        String REGEX = "(localhost|((\\d|[1-9]\\d|1\\d{2}|2[0-4]\\d|25[0-5])\\.){3}(25[0-5]|2[0-4]\\d|1\\d{2}|[1-9]?\\d))(:\\d{0,5})";
        Pattern pattern = Pattern.compile(REGEX);
        String[] urls = {"http://localhost:8080", "192.168.0.1:8080", "192.168.0.1:8080/refactor",
                "192.168.0.1:8080/refactor/test", "192.168.0.1:8080/refactor/test/test", "192.168.0.1:8080/refactor/test/test/test",
                "192.168.0.1:8080/refactor/test/test/test/test", "192.168.0.1:8080/refactor/test/test/test/test", "192.168.0.1:8080"};
        for (String url : urls) {
            Matcher matcher = pattern.matcher(url);
            if (matcher.find()) {
                System.out.println(url + ": " + matcher.group(0));
                System.out.println(matcher.replaceAll("refactor-service"));
            } else {
                System.out.println(url + ": " + "false");
            }
        }
        String PORT = "(:\\d{0,5})";
        pattern = Pattern.compile(PORT);
        for (String url : urls) {
            Matcher matcher = pattern.matcher(url);
            if (matcher.find()) {
                System.out.println(url + ": " + matcher.group(0));
                System.out.println(matcher.replaceAll("8080"));
            }
        }
    }
}
