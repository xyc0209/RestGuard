package com.example.refactor.base.item;

import com.github.javaparser.ast.expr.Expression;
import lombok.Data;


@Data
public class StringVariableItem {
    private Expression current; // 当前节点
    private String value; // 值
    private StringVariableItem prev; // 前一个节点

    public StringVariableItem(Expression current, String value, StringVariableItem prev) {
        this.current = current;
        this.value = value;
        this.prev = prev;
    }

    public StringVariableItem(Expression current, String value) {
        this.current = current;
        this.value = value;
    }

    public StringVariableItem(Expression current) {
        this.current = current;
    }

    public StringVariableItem() {}
}
