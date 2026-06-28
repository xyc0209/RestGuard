package com.example.refactor.service;

import java.io.IOException;


public interface EndpointBasedServiceInteractionRefactorService {

    void replaceEndpointHttpRequest(String microserviceSystemPath) throws IOException;
}
