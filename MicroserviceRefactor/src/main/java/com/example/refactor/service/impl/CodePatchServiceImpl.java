package com.example.refactor.service.impl;

import com.example.refactor.base.enumeration.CodePatchType;
import com.example.refactor.entity.PatchApplyOptions;
import com.example.refactor.entity.request.BuildCompileRequest;
import com.example.refactor.entity.request.CodePatchApplyRequest;
import com.example.refactor.entity.response.CodePatchApplyResponse;
import com.example.refactor.entity.response.CodePatchFileResult;
import com.example.refactor.service.BuildCompileService;
import com.example.refactor.service.CodePatchService;
import com.example.refactor.utils.CommonImportRegistry;
import com.github.javaparser.StaticJavaParser;
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.ImportDeclaration;
import com.github.javaparser.ast.NodeList;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.ConstructorDeclaration;
import com.github.javaparser.ast.body.FieldDeclaration;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.Parameter;
import com.github.javaparser.ast.expr.AnnotationExpr;
import com.github.javaparser.ast.expr.FieldAccessExpr;
import com.github.javaparser.ast.expr.NameExpr;
import com.github.javaparser.ast.type.ClassOrInterfaceType;
import com.github.javaparser.ast.type.Type;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.util.CollectionUtils;
import org.springframework.util.StringUtils;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.LinkedList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;


@Slf4j
@Service
public class CodePatchServiceImpl implements CodePatchService {

    @Autowired
    private BuildCompileService buildCompileService;

    @Override
    public CodePatchApplyResponse apply(CodePatchApplyRequest request) throws Exception {
        validateRequest(request);

        PatchApplyOptions options = request.getOptions() == null ? new PatchApplyOptions() : request.getOptions();
        boolean dryRun = Boolean.TRUE.equals(options.getDryRun());
        List<CodePatchFileResult> fileResults;
        if (CodePatchType.CLASS_FRAGMENT_BATCH.equals(request.getType())) {
            fileResults = applyClassFragmentBatch(request, options, dryRun);
        } else if (CodePatchType.METHOD_FRAGMENT.equals(request.getType())) {
            fileResults = applyMethodFragment(request, options, dryRun);
        } else {
            throw new IllegalArgumentException("Unsupported code patch type: " + request.getType());
        }

        CodePatchApplyResponse response = new CodePatchApplyResponse();
        response.setProjectPath(new File(request.getProjectPath()).getCanonicalPath());
        response.setType(request.getType());
        response.setDryRun(dryRun);
        response.setFileResults(fileResults);
        response.setAppliedCount(countSuccess(fileResults));
        response.setFailedCount(fileResults.size() - response.getAppliedCount());
        response.setSuccess(response.getFailedCount() == 0);

        if (response.isSuccess() && !dryRun && Boolean.TRUE.equals(options.getCompileAfterApply())) {
            BuildCompileRequest compileRequest = new BuildCompileRequest();
            compileRequest.setLocalProjectPath(request.getProjectPath());
            compileRequest.setMavenExecutable(options.getMavenExecutable());
            compileRequest.setJavaHome(options.getJavaHome());
            compileRequest.setMavenSearchStartPath(selectMavenSearchStartPath(fileResults));
            compileRequest.setTimeoutSeconds(options.getTimeoutSeconds());
            response.setCompileResult(buildCompileService.compile(compileRequest));
            response.setSuccess(response.getCompileResult() != null && response.getCompileResult().isSuccess());
            if (!response.isSuccess() && Boolean.TRUE.equals(options.getBackupOriginalFile())) {
                rollbackBackupFiles(fileResults);
            }
        }
        return response;
    }

    private void validateRequest(CodePatchApplyRequest request) throws Exception {
        if (request == null) {
            throw new IllegalArgumentException("Request body cannot be null.");
        }
        if (!StringUtils.hasText(request.getProjectPath())) {
            throw new IllegalArgumentException("projectPath cannot be empty.");
        }
        File projectDirectory = new File(request.getProjectPath()).getCanonicalFile();
        if (!projectDirectory.exists() || !projectDirectory.isDirectory()) {
            throw new IllegalArgumentException("projectPath does not exist: " + projectDirectory.getAbsolutePath());
        }
        if (request.getType() == null) {
            throw new IllegalArgumentException("type cannot be null.");
        }
        if (!StringUtils.hasText(request.getCode())) {
            throw new IllegalArgumentException("code cannot be empty.");
        }
        if (CollectionUtils.isEmpty(request.getTargetFiles())) {
            throw new IllegalArgumentException("targetFiles cannot be empty.");
        }
        for (String targetFile : request.getTargetFiles()) {
            File file = new File(targetFile).getCanonicalFile();
            if (!file.exists() || !file.isFile()) {
                throw new IllegalArgumentException("targetFile does not exist: " + file.getAbsolutePath());
            }
        }
    }

    private List<CodePatchFileResult> applyClassFragmentBatch(CodePatchApplyRequest request,
                                                              PatchApplyOptions options,
                                                              boolean dryRun) throws Exception {
        CompilationUnit fragmentUnit = StaticJavaParser.parse(request.getCode());
        List<ClassOrInterfaceDeclaration> fragmentClasses = fragmentUnit.findAll(ClassOrInterfaceDeclaration.class);
        if (fragmentClasses.isEmpty()) {
            throw new IllegalArgumentException("No class fragment was found in code.");
        }

        Map<String, File> targetFileByClassName = getTargetFileByClassName(request.getTargetFiles());
        List<CodePatchFileResult> results = new ArrayList<>();
        for (ClassOrInterfaceDeclaration fragmentClass : fragmentClasses) {
            CodePatchFileResult result = new CodePatchFileResult();
            result.setClassName(fragmentClass.getNameAsString());
            result.setActions(new ArrayList<>());

            File targetFile = targetFileByClassName.get(fragmentClass.getNameAsString());
            if (targetFile == null) {
                result.setSuccess(false);
                result.setMessage("Target file was not found for class: " + fragmentClass.getNameAsString());
                results.add(result);
                continue;
            }

            result.setTargetFile(targetFile.getAbsolutePath());
            try {
                CompilationUnit targetUnit = StaticJavaParser.parse(targetFile);
                ClassOrInterfaceDeclaration targetClass = findClass(targetUnit, fragmentClass.getNameAsString())
                        .orElseThrow(() -> new IllegalArgumentException("Target class was not found: " + fragmentClass.getNameAsString()));
                mergeClass(fragmentClass, targetClass, result.getActions());
                mergeImports(fragmentUnit, targetUnit, result.getActions());
                addCommonImports(fragmentClass, targetUnit, result.getActions());
                writeTargetFile(targetFile, targetUnit, result, options, dryRun);
                result.setSuccess(true);
                result.setMessage(dryRun ? "Class fragment merge preview completed." : "Class fragment merged.");
            } catch (Exception e) {
                result.setSuccess(false);
                result.setMessage(e.getMessage());
            }
            results.add(result);
        }
        return results;
    }

    private List<CodePatchFileResult> applyMethodFragment(CodePatchApplyRequest request,
                                                          PatchApplyOptions options,
                                                          boolean dryRun) throws Exception {
        MethodDeclaration patchMethod = parseMethodDeclaration(request.getCode());
        List<CodePatchFileResult> results = new ArrayList<>();
        boolean controllerHandled = false;

        for (String targetFilePath : request.getTargetFiles()) {
            File targetFile = new File(targetFilePath).getCanonicalFile();
            try {
                CompilationUnit targetUnit = StaticJavaParser.parse(targetFile);
                ClassOrInterfaceDeclaration targetClass = targetUnit.findFirst(ClassOrInterfaceDeclaration.class)
                        .orElseThrow(() -> new IllegalArgumentException("Target class was not found in file."));
                if (!isControllerClass(targetClass)) {
                    continue;
                }

                Optional<MethodDeclaration> oldMethod = findMethod(targetClass, patchMethod);
                CodePatchFileResult result = new CodePatchFileResult();
                result.setClassName(targetClass.getNameAsString());
                result.setTargetFile(targetFile.getAbsolutePath());
                result.setActions(new ArrayList<>());
                if (oldMethod.isPresent()) {
                    oldMethod.get().replace(patchMethod.clone());
                    result.getActions().add("REPLACE_METHOD:" + methodSignature(patchMethod));
                } else {
                    targetClass.addMember(patchMethod.clone());
                    result.getActions().add("ADD_METHOD:" + methodSignature(patchMethod));
                }
                addCommonImports(patchMethod, targetUnit, result.getActions());
                writeTargetFile(targetFile, targetUnit, result, options, dryRun);
                result.setSuccess(true);
                result.setMessage(dryRun ? "Method fragment merge preview completed." : "Method fragment merged.");
                results.add(result);
                controllerHandled = true;
                break;
            } catch (Exception e) {
                CodePatchFileResult result = new CodePatchFileResult();
                result.setTargetFile(targetFile.getAbsolutePath());
                result.setActions(new ArrayList<>());
                result.setSuccess(false);
                result.setMessage(e.getMessage());
                results.add(result);
            }
        }

        if (results.isEmpty() || !controllerHandled && allResultsFailed(results)) {
            CodePatchFileResult result = new CodePatchFileResult();
            result.setActions(new ArrayList<>());
            result.setSuccess(false);
            result.setMessage("No controller target file was found for method: " + methodSignature(patchMethod));
            results.add(result);
        }

        return results;
    }

    private Map<String, File> getTargetFileByClassName(List<String> targetFiles) throws Exception {
        Map<String, File> targetFileByClassName = new LinkedHashMap<>();
        for (String targetFilePath : targetFiles) {
            File targetFile = new File(targetFilePath).getCanonicalFile();
            CompilationUnit targetUnit = StaticJavaParser.parse(targetFile);
            List<ClassOrInterfaceDeclaration> classes = targetUnit.findAll(ClassOrInterfaceDeclaration.class);
            for (ClassOrInterfaceDeclaration clazz : classes) {
                targetFileByClassName.put(clazz.getNameAsString(), targetFile);
            }
        }
        return targetFileByClassName;
    }

    private Optional<ClassOrInterfaceDeclaration> findClass(CompilationUnit unit, String className) {
        return unit.findAll(ClassOrInterfaceDeclaration.class)
                .stream()
                .filter(clazz -> className.equals(clazz.getNameAsString()))
                .findFirst();
    }

    private void mergeClass(ClassOrInterfaceDeclaration fragmentClass,
                            ClassOrInterfaceDeclaration targetClass,
                            List<String> actions) {
        mergeClassDeclaration(fragmentClass, targetClass, actions);
        for (BodyDeclaration<?> member : fragmentClass.getMembers()) {
            if (member.isFieldDeclaration()) {
                mergeField(member.asFieldDeclaration(), targetClass, actions);
            } else if (member.isMethodDeclaration()) {
                mergeMethod(member.asMethodDeclaration(), targetClass, actions);
            } else if (member.isConstructorDeclaration()) {
                mergeConstructor(member.asConstructorDeclaration(), targetClass, actions);
            } else if (member.isClassOrInterfaceDeclaration()) {
                mergeInnerClass(member.asClassOrInterfaceDeclaration(), targetClass, actions);
            }
        }
    }

    private void mergeClassDeclaration(ClassOrInterfaceDeclaration fragmentClass,
                                       ClassOrInterfaceDeclaration targetClass,
                                       List<String> actions) {
        for (AnnotationExpr annotation : fragmentClass.getAnnotations()) {
            if (!hasAnnotation(targetClass.getAnnotations(), annotation)) {
                targetClass.addAnnotation(annotation.clone());
                actions.add("ADD_CLASS_ANNOTATION:" + annotation.getNameAsString());
            }
        }
        if (fragmentClass.getExtendedTypes() != null && !fragmentClass.getExtendedTypes().isEmpty()) {
            targetClass.setExtendedTypes(cloneTypes(fragmentClass.getExtendedTypes()));
            actions.add("SET_EXTENDS:" + fragmentClass.getExtendedTypes());
        }
        if (fragmentClass.getImplementedTypes() != null && !fragmentClass.getImplementedTypes().isEmpty()) {
            targetClass.setImplementedTypes(cloneTypes(fragmentClass.getImplementedTypes()));
            actions.add("SET_IMPLEMENTS:" + fragmentClass.getImplementedTypes());
        }
    }

    private void mergeField(FieldDeclaration fragmentField,
                            ClassOrInterfaceDeclaration targetClass,
                            List<String> actions) {
        for (String fieldName : getFieldNames(fragmentField)) {
            Optional<FieldDeclaration> oldField = findField(targetClass, fieldName);
            if (oldField.isPresent()) {
                oldField.get().replace(fragmentField.clone());
                actions.add("REPLACE_FIELD:" + fieldName);
            } else {
                targetClass.addMember(fragmentField.clone());
                actions.add("ADD_FIELD:" + fieldName);
            }
        }
    }

    private void mergeMethod(MethodDeclaration fragmentMethod,
                             ClassOrInterfaceDeclaration targetClass,
                             List<String> actions) {
        Optional<MethodDeclaration> oldMethod = findMethod(targetClass, fragmentMethod);
        if (oldMethod.isPresent()) {
            oldMethod.get().replace(fragmentMethod.clone());
            actions.add("REPLACE_METHOD:" + methodSignature(fragmentMethod));
        } else {
            targetClass.addMember(fragmentMethod.clone());
            actions.add("ADD_METHOD:" + methodSignature(fragmentMethod));
        }
    }

    private void mergeConstructor(ConstructorDeclaration fragmentConstructor,
                                  ClassOrInterfaceDeclaration targetClass,
                                  List<String> actions) {
        Optional<ConstructorDeclaration> oldConstructor = targetClass.getConstructors()
                .stream()
                .filter(constructor -> parameterSignature(constructor.getParameters())
                        .equals(parameterSignature(fragmentConstructor.getParameters())))
                .findFirst();
        if (oldConstructor.isPresent()) {
            oldConstructor.get().replace(fragmentConstructor.clone());
            actions.add("REPLACE_CONSTRUCTOR:" + parameterSignature(fragmentConstructor.getParameters()));
        } else {
            targetClass.addMember(fragmentConstructor.clone());
            actions.add("ADD_CONSTRUCTOR:" + parameterSignature(fragmentConstructor.getParameters()));
        }
    }

    private void mergeInnerClass(ClassOrInterfaceDeclaration fragmentInnerClass,
                                 ClassOrInterfaceDeclaration targetClass,
                                 List<String> actions) {
        Optional<ClassOrInterfaceDeclaration> oldInnerClass = targetClass.getMembers()
                .stream()
                .filter(BodyDeclaration::isClassOrInterfaceDeclaration)
                .map(BodyDeclaration::asClassOrInterfaceDeclaration)
                .filter(innerClass -> fragmentInnerClass.getNameAsString().equals(innerClass.getNameAsString()))
                .findFirst();
        if (oldInnerClass.isPresent()) {
            oldInnerClass.get().replace(fragmentInnerClass.clone());
            actions.add("REPLACE_INNER_CLASS:" + fragmentInnerClass.getNameAsString());
        } else {
            targetClass.addMember(fragmentInnerClass.clone());
            actions.add("ADD_INNER_CLASS:" + fragmentInnerClass.getNameAsString());
        }
    }

    private MethodDeclaration parseMethodDeclaration(String code) {
        BodyDeclaration<?> declaration = StaticJavaParser.parseBodyDeclaration(code);
        if (!declaration.isMethodDeclaration()) {
            throw new IllegalArgumentException("Code is not a method fragment.");
        }
        return declaration.asMethodDeclaration();
    }

    private Optional<FieldDeclaration> findField(ClassOrInterfaceDeclaration targetClass, String fieldName) {
        return targetClass.getFields()
                .stream()
                .filter(field -> getFieldNames(field).contains(fieldName))
                .findFirst();
    }

    private Optional<MethodDeclaration> findMethod(ClassOrInterfaceDeclaration targetClass, MethodDeclaration method) {
        return targetClass.getMethodsByName(method.getNameAsString())
                .stream()
                .filter(candidate -> parameterSignature(candidate.getParameters()).equals(parameterSignature(method.getParameters())))
                .findFirst();
    }

    private boolean isControllerClass(ClassOrInterfaceDeclaration targetClass) {
        return targetClass.getAnnotations()
                .stream()
                .anyMatch(annotation -> "Controller".equals(annotation.getNameAsString())
                        || "RestController".equals(annotation.getNameAsString()));
    }

    private List<String> getFieldNames(FieldDeclaration field) {
        List<String> fieldNames = new LinkedList<>();
        field.getVariables().forEach(variable -> fieldNames.add(variable.getNameAsString()));
        return fieldNames;
    }

    private String methodSignature(MethodDeclaration method) {
        return method.getNameAsString() + parameterSignature(method.getParameters());
    }

    private String parameterSignature(NodeList<Parameter> parameters) {
        List<String> types = new ArrayList<>();
        for (Parameter parameter : parameters) {
            types.add(normalizeType(parameter.getType().asString()));
        }
        return "(" + String.join(",", types) + ")";
    }

    private String normalizeType(String type) {
        return type.replace(" ", "")
                .replace("...", "[]");
    }

    private boolean hasAnnotation(NodeList<AnnotationExpr> annotations, AnnotationExpr annotation) {
        return annotations.stream().anyMatch(current -> current.toString().equals(annotation.toString())
                || current.getNameAsString().equals(annotation.getNameAsString()));
    }

    private NodeList<ClassOrInterfaceType> cloneTypes(NodeList<ClassOrInterfaceType> types) {
        NodeList<ClassOrInterfaceType> clonedTypes = new NodeList<>();
        for (ClassOrInterfaceType type : types) {
            clonedTypes.add(type.clone());
        }
        return clonedTypes;
    }

    private void mergeImports(CompilationUnit fragmentUnit, CompilationUnit targetUnit, List<String> actions) {
        fragmentUnit.getImports().forEach(importDeclaration -> {
            if (!targetUnit.getImports().contains(importDeclaration)) {
                targetUnit.addImport(importDeclaration.clone());
                actions.add("ADD_IMPORT:" + importDeclaration.getNameAsString());
            }
        });
    }

    private void addCommonImports(ClassOrInterfaceDeclaration fragmentClass,
                                  CompilationUnit targetUnit,
                                  List<String> actions) {
        Set<String> simpleNames = collectCommonImportCandidates(fragmentClass);
        addCommonImports(simpleNames, targetUnit, actions);
    }

    private void addCommonImports(MethodDeclaration method,
                                  CompilationUnit targetUnit,
                                  List<String> actions) {
        Set<String> simpleNames = collectCommonImportCandidates(method);
        addCommonImports(simpleNames, targetUnit, actions);
    }

    private Set<String> collectCommonImportCandidates(ClassOrInterfaceDeclaration fragmentClass) {
        Set<String> simpleNames = new LinkedHashSet<>();
        fragmentClass.findAll(AnnotationExpr.class)
                .forEach(annotation -> simpleNames.add(annotation.getNameAsString()));
        fragmentClass.findAll(ClassOrInterfaceType.class)
                .forEach(type -> simpleNames.add(type.getNameAsString()));
        fragmentClass.getExtendedTypes()
                .forEach(type -> simpleNames.add(type.getNameAsString()));
        fragmentClass.getImplementedTypes()
                .forEach(type -> simpleNames.add(type.getNameAsString()));
        return simpleNames;
    }

    private Set<String> collectCommonImportCandidates(MethodDeclaration method) {
        Set<String> simpleNames = new LinkedHashSet<>();
        method.findAll(AnnotationExpr.class)
                .forEach(annotation -> simpleNames.add(annotation.getNameAsString()));
        method.findAll(ClassOrInterfaceType.class)
                .forEach(type -> simpleNames.add(type.getNameAsString()));
        method.findAll(NameExpr.class)
                .forEach(expression -> simpleNames.add(expression.getNameAsString()));
        method.findAll(FieldAccessExpr.class)
                .forEach(expression -> {
                    if (expression.getScope().isNameExpr()) {
                        simpleNames.add(expression.getScope().asNameExpr().getNameAsString());
                    }
                });
        addTypeName(method.getType(), simpleNames);
        method.getParameters().forEach(parameter -> addTypeName(parameter.getType(), simpleNames));
        return simpleNames;
    }

    private void addTypeName(Type type, Set<String> simpleNames) {
        if (type == null) {
            return;
        }
        if (type.isClassOrInterfaceType()) {
            simpleNames.add(type.asClassOrInterfaceType().getNameAsString());
        }
    }

    private void addCommonImports(Set<String> simpleNames,
                                  CompilationUnit targetUnit,
                                  List<String> actions) {
        for (String simpleName : simpleNames) {
            Optional<String> qualifiedName = CommonImportRegistry.findImport(simpleName);
            if (!qualifiedName.isPresent() || shouldSkipImport(simpleName, qualifiedName.get(), targetUnit)) {
                continue;
            }
            targetUnit.addImport(qualifiedName.get());
            actions.add("ADD_IMPORT:" + qualifiedName.get());
        }
    }

    private boolean shouldSkipImport(String simpleName, String qualifiedName, CompilationUnit targetUnit) {
        if (qualifiedName.startsWith("java.lang.")) {
            return true;
        }
        if (targetUnit.getImports().stream().anyMatch(importDeclaration -> importMatches(importDeclaration, simpleName, qualifiedName))) {
            return true;
        }
        return targetUnit.getPackageDeclaration()
                .map(packageDeclaration -> qualifiedName.equals(packageDeclaration.getNameAsString() + "." + simpleName))
                .orElse(false);
    }

    private boolean importMatches(ImportDeclaration importDeclaration, String simpleName, String qualifiedName) {
        if (importDeclaration.isAsterisk()) {
            int lastDotIndex = qualifiedName.lastIndexOf('.');
            return lastDotIndex > 0 && importDeclaration.getNameAsString().equals(qualifiedName.substring(0, lastDotIndex));
        }
        return importDeclaration.getNameAsString().equals(qualifiedName)
                || importDeclaration.getNameAsString().endsWith("." + simpleName);
    }

    private void writeTargetFile(File targetFile,
                                 CompilationUnit targetUnit,
                                 CodePatchFileResult result,
                                 PatchApplyOptions options,
                                 boolean dryRun) throws Exception {
        if (dryRun) {
            return;
        }
        if (Boolean.TRUE.equals(options.getBackupOriginalFile())) {
            String timestamp = new SimpleDateFormat("yyyyMMddHHmmss").format(new Date());
            File backupFile = new File(targetFile.getParentFile(), targetFile.getName() + "." + timestamp + ".bak");
            Files.copy(targetFile.toPath(), backupFile.toPath(), StandardCopyOption.REPLACE_EXISTING);
            result.setBackupFile(backupFile.getAbsolutePath());
            result.getActions().add("BACKUP_FILE:" + backupFile.getAbsolutePath());
        }
        Files.write(targetFile.toPath(), targetUnit.toString().getBytes(StandardCharsets.UTF_8));
    }

    private void rollbackBackupFiles(List<CodePatchFileResult> fileResults) {
        for (CodePatchFileResult result : fileResults) {
            if (!result.isSuccess() || !StringUtils.hasText(result.getTargetFile()) || !StringUtils.hasText(result.getBackupFile())) {
                continue;
            }
            try {
                File targetFile = new File(result.getTargetFile()).getCanonicalFile();
                File backupFile = new File(result.getBackupFile()).getCanonicalFile();
                if (backupFile.exists() && backupFile.isFile()) {
                    Files.copy(backupFile.toPath(), targetFile.toPath(), StandardCopyOption.REPLACE_EXISTING);
                    result.getActions().add("ROLLBACK_FILE:" + targetFile.getAbsolutePath());
                    result.setMessage(result.getMessage() + " Compile failed, rolled back to backup file.");
                }
            } catch (Exception e) {
                result.getActions().add("ROLLBACK_FAILED:" + e.getMessage());
                result.setMessage(result.getMessage() + " Compile failed, rollback failed: " + e.getMessage());
            }
        }
    }

    private int countSuccess(List<CodePatchFileResult> fileResults) {
        int count = 0;
        for (CodePatchFileResult result : fileResults) {
            if (result.isSuccess()) {
                count++;
            }
        }
        return count;
    }

    private boolean allResultsFailed(List<CodePatchFileResult> fileResults) {
        for (CodePatchFileResult result : fileResults) {
            if (result.isSuccess()) {
                return false;
            }
        }
        return true;
    }

    private String selectMavenSearchStartPath(List<CodePatchFileResult> fileResults) {
        for (CodePatchFileResult result : fileResults) {
            if (result.isSuccess() && StringUtils.hasText(result.getTargetFile())
                    && StringUtils.hasText(result.getClassName())
                    && result.getClassName().endsWith("Controller")) {
                return result.getTargetFile();
            }
        }
        for (CodePatchFileResult result : fileResults) {
            if (result.isSuccess() && StringUtils.hasText(result.getTargetFile())) {
                return result.getTargetFile();
            }
        }
        return null;
    }
}
