package com.example.refactor.config.helper;

import com.example.refactor.config.TemplatesConfig;
import lombok.Getter;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;


@Component
public class ConfigHelper {

    @Getter
    private static TemplatesConfig templatesConfig;

    public ConfigHelper(@Autowired TemplatesConfig templatesConfig) {
        ConfigHelper.templatesConfig = templatesConfig;
    }
}
