package com.example.refactor.base.enumeration;


public enum RequestMethod {

    GET,
    POST,
    PUT,
    PATCH,
    DELETE;

    @Override
    public String toString() {
        return "Request." + super.toString();
    }
}
