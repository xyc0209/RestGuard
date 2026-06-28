package com.example.refactor.service;

import org.codehaus.plexus.util.xml.pull.XmlPullParserException;

import java.io.IOException;


public interface UnnecessarySettingsRefactorService {

    void addConfigCenter(String microserviceSystemPath, String discovery) throws XmlPullParserException, IOException;
}
