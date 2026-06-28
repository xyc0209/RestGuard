package com.example.refactor.service;

import org.codehaus.plexus.util.xml.pull.XmlPullParserException;

import java.io.IOException;


public interface NoServiceDiscoveryPatternRefactorService {

    void addServiceDiscovery(String microserviceSystemPath, String discovery) throws IOException, XmlPullParserException;
}
