package com.example.refactor;

import com.example.refactor.service.EndpointBasedServiceInteractionRefactorService;
import com.example.refactor.service.NoApiGatewayRefactorService;
import com.example.refactor.service.NoServiceDiscoveryPatternRefactorService;
import com.example.refactor.service.UnnecessarySettingsRefactorService;
import org.codehaus.plexus.util.xml.pull.XmlPullParserException;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;

import java.io.IOException;

@SpringBootTest
class MicroserviceRefactorApplicationTests {

    @Autowired
    NoServiceDiscoveryPatternRefactorService noServiceDiscoveryPatternRefactorService;

    @Autowired
    EndpointBasedServiceInteractionRefactorService endpointBasedServiceInteractionRefactorService;

    @Autowired
    NoApiGatewayRefactorService noApiGatewayRefactorService;

    @Autowired
    UnnecessarySettingsRefactorService unnecessarySettingsRefactorService;

    @Test
    void contextLoads() {
    }

    @Test
    void test() throws XmlPullParserException, IOException {
        // noServiceDiscoveryPatternRefactorService.addServiceDiscovery("F:/Java/SpringCloudStudy",
        //        "eureka");
        // noServiceDiscoveryPatternRefactorService.addServiceDiscovery("F:/Java/MicroserviceRefactorLab/test1/spring-cloud-movie-recommendation-master", "eureka");
        // noServiceDiscoveryPatternRefactorService.addServiceDiscovery("F:\\Java\\MicroserviceRefactorLab\\test1\\delivery-system-master", "eureka");
        noServiceDiscoveryPatternRefactorService.addServiceDiscovery("F:\\Java\\MicroserviceRefactorLab\\test1\\freddys-bbq-master", "eureka");
    }

    @Test
    void EndpointBasedServiceInteractionRefactorServiceTest() throws IOException {
        endpointBasedServiceInteractionRefactorService.replaceEndpointHttpRequest("F:\\Java\\MicroserviceRefactorLab\\PropertyManagementCloud");
        // endpointBasedServiceInteractionRefactorService.replaceEndpointHttpRequest("F:\\Java\\SpringCloudStudy");
        // endpointBasedServiceInteractionRefactorService.replaceEndpointHttpRequest("F:\\Java\\MicroserviceRefactorLab\\test1\\spring-cloud-movie-recommendation-master");
        // endpointBasedServiceInteractionRefactorService.replaceEndpointHttpRequest("F:\\Java\\MicroserviceRefactorLab\\test1\\delivery-system-master");
        // endpointBasedServiceInteractionRefactorService.replaceEndpointHttpRequest("F:\\Java\\MicroserviceRefactorLab\\test1\\freddys-bbq-master");
        // endpointBasedServiceInteractionRefactorService.replaceEndpointHttpRequest("F:\\Java\\MicroserviceRefactorLab\\test1\\LakesideMutual-Spring-Term-2020");
        // endpointBasedServiceInteractionRefactorService.replaceEndpointHttpRequest("F:\\Java\\MicroserviceRefactorLab\\test1\\mall4cloud-3.3\\mall4cloud-3.3");
    }

    @Test
    void NoApiGatewayRefactorServiceTest() throws Exception {
        // noApiGatewayRefactorService.addApiGateway("F:\\Java\\SpringCloudStudy", "eureka");
        // noApiGatewayRefactorService.addApiGateway("F:\\Java\\MicroserviceRefactorLab\\test1\\spring-cloud-movie-recommendation-master", "eureka");
        // noApiGatewayRefactorService.addApiGateway("F:\\Java\\MicroserviceRefactorLab\\test1\\delivery-system-master", "eureka");
        // noApiGatewayRefactorService.addApiGateway("F:\\Java\\MicroserviceRefactorLab\\test1\\freddys-bbq-master", "eureka");
        // noApiGatewayRefactorService.addApiGateway("F:\\Java\\MicroserviceRefactorLab\\PropertyManagementCloud", "nacos");
        // noApiGatewayRefactorService.addApiGateway("F:\\Java\\MicroserviceRefactorLab\\test1\\LakesideMutual-Spring-Term-2020", "eureka");
        // noApiGatewayRefactorService.addApiGateway("F:\\Java\\MicroserviceRefactorLab\\test1\\apollo-2.3.0", "eureka");
        noApiGatewayRefactorService.addApiGateway("F:\\Java\\MicroserviceRefactorLab\\test1\\train-ticket-1.0.0", "nacos");
    }

    @Test
    void UnnecessarySettingsRefactorServiceTest() throws IOException, XmlPullParserException {
        // unnecessarySettingsRefactorService.addConfigCenter("F:\\Java\\SpringCloudStudy", "eureka");
        // unnecessarySettingsRefactorService.addConfigCenter("F:\\Java\\MicroserviceRefactorLab\\test1\\spring-cloud-movie-recommendation-master", "eureka");
        unnecessarySettingsRefactorService.addConfigCenter("F:\\Java\\MicroserviceRefactorLab\\test1\\freddys-bbq-master", "eureka");
    }
}
