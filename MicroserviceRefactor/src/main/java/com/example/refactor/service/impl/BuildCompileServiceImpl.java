package com.example.refactor.service.impl;

import com.example.refactor.entity.request.BuildCompileRequest;
import com.example.refactor.entity.response.BuildCompileResponse;
import com.example.refactor.service.BuildCompileService;
import lombok.extern.slf4j.Slf4j;
import org.apache.maven.model.Model;
import org.apache.maven.model.Parent;
import org.apache.maven.model.io.xpp3.MavenXpp3Reader;
import org.codehaus.plexus.util.xml.pull.XmlPullParserException;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.Charset;
import java.nio.file.FileVisitOption;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;


@Slf4j
@Service
public class BuildCompileServiceImpl implements BuildCompileService {

    private static final long DEFAULT_TIMEOUT_SECONDS = 600L;

    private static final int MAX_SEARCH_DEPTH = 3;

    private static final String LOCAL_REPOSITORY_PATH = "D:\\maven-reposity";

    private static final MavenXpp3Reader MAVEN_READER = new MavenXpp3Reader();

    @Override
    public BuildCompileResponse compile(BuildCompileRequest request) throws Exception {
        validateRequest(request);
        long startedAt = System.currentTimeMillis();

        File projectDirectory = prepareProjectDirectory(request);
        CompileTarget compileTarget = locateCompileTarget(projectDirectory, request.getMavenSearchStartPath());
        BuildCompileResponse result = new BuildCompileResponse();
        result.setSource(StringUtils.hasText(request.getGitUrl()) ? "git" : "local");
        result.setProjectPath(projectDirectory.getAbsolutePath());
        result.setMavenProjectPath(compileTarget.getExecutionDirectory().getAbsolutePath());

        List<String> command = buildMavenCompileCommand(request, compileTarget);
        result.setCommand(command);
        log.info("Build command: {}", command);
        try {
            CommandResult commandResult = runCommand(command, compileTarget.getExecutionDirectory(), timeoutSeconds(request), request.getJavaHome());
            result.setSuccess(commandResult.getExitCode() == 0);
            result.setExitCode(commandResult.getExitCode());
            result.setOutput(commandResult.getOutput());
            result.setMessage(result.isSuccess() ? "Maven compile completed successfully." : "Maven compile failed.");
        } catch (Exception e) {
            result.setSuccess(false);
            result.setExitCode(-1);
            result.setOutput(e.getMessage());
            result.setMessage("Maven compile could not be started or completed.");
        }
        result.setDurationMillis(System.currentTimeMillis() - startedAt);
        return result;
    }

    private void validateRequest(BuildCompileRequest request) {
        if (request == null) {
            throw new IllegalArgumentException("Request body cannot be null.");
        }
        boolean hasLocalPath = StringUtils.hasText(request.getLocalProjectPath());
        boolean hasGitUrl = StringUtils.hasText(request.getGitUrl());
        if (hasLocalPath == hasGitUrl) {
            throw new IllegalArgumentException("Provide exactly one of localProjectPath or gitUrl.");
        }
    }

    private File prepareProjectDirectory(BuildCompileRequest request) throws Exception {
        if (StringUtils.hasText(request.getLocalProjectPath())) {
            File localProject = new File(request.getLocalProjectPath()).getCanonicalFile();
            if (!localProject.exists() || !localProject.isDirectory()) {
                throw new IllegalArgumentException("Local project directory does not exist: " + localProject.getAbsolutePath());
            }
            return localProject;
        }

        File workspace = getWorkspace(request);
        Files.createDirectories(workspace.toPath());
        File targetDirectory = new File(workspace, getRepositoryName(request.getGitUrl())).getCanonicalFile();

        if (targetDirectory.exists() && Boolean.TRUE.equals(request.getForceClone())) {
            deleteDirectory(targetDirectory.toPath());
        }
        if (!targetDirectory.exists()) {
            runCommand(buildGitCloneCommand(request.getGitUrl(), targetDirectory), workspace, timeoutSeconds(request));
        }
        if (StringUtils.hasText(request.getCheckoutRef())) {
            runCommand(buildGitCheckoutCommand(request.getCheckoutRef()), targetDirectory, timeoutSeconds(request));
        }
        return targetDirectory;
    }

    private File getWorkspace(BuildCompileRequest request) throws IOException {
        if (StringUtils.hasText(request.getWorkspacePath())) {
            return new File(request.getWorkspacePath()).getCanonicalFile();
        }
        return new File(System.getProperty("user.dir"), "build-workspace").getCanonicalFile();
    }

    private String getRepositoryName(String gitUrl) {
        String normalized = gitUrl;
        int slashIndex = Math.max(normalized.lastIndexOf('/'), normalized.lastIndexOf(':'));
        if (slashIndex >= 0) {
            normalized = normalized.substring(slashIndex + 1);
        }
        if (normalized.endsWith(".git")) {
            normalized = normalized.substring(0, normalized.length() - 4);
        }
        normalized = normalized.replaceAll("[^A-Za-z0-9._-]", "_");
        return StringUtils.hasText(normalized) ? normalized : "repo";
    }

    private File locateMavenProjectDirectory(File projectDirectory) throws IOException {
        File directPom = new File(projectDirectory, "pom.xml");
        if (directPom.exists()) {
            return projectDirectory;
        }

        try (Stream<Path> paths = Files.find(projectDirectory.toPath(), MAX_SEARCH_DEPTH,
                (path, attributes) -> attributes.isRegularFile() && "pom.xml".equals(path.getFileName().toString()),
                FileVisitOption.FOLLOW_LINKS)) {
            Path pomPath = paths.sorted().findFirst()
                    .orElseThrow(() -> new IllegalArgumentException("pom.xml was not found under: " + projectDirectory.getAbsolutePath()));
            return pomPath.getParent().toFile().getCanonicalFile();
        }
    }

    private CompileTarget locateCompileTarget(File projectDirectory, String searchStartPath) throws IOException {
        File moduleDirectory = locateMavenProjectDirectory(projectDirectory, searchStartPath);
        File parentDirectory = locateParentMavenProjectDirectory(projectDirectory, moduleDirectory);
        if (parentDirectory != null && !parentDirectory.getCanonicalFile().equals(moduleDirectory.getCanonicalFile())) {
            String moduleSelector = parentDirectory.toPath()
                    .relativize(moduleDirectory.toPath())
                    .toString()
                    .replace(File.separatorChar, '/');
            return new CompileTarget(parentDirectory, moduleDirectory, moduleSelector);
        }
        return new CompileTarget(moduleDirectory, moduleDirectory, null);
    }

    private File locateMavenProjectDirectory(File projectDirectory, String searchStartPath) throws IOException {
        File moduleDirectory = locateMavenProjectDirectoryUpward(projectDirectory, searchStartPath);
        if (moduleDirectory != null) {
            return moduleDirectory;
        }
        return locateMavenProjectDirectory(projectDirectory);
    }

    private File locateMavenProjectDirectoryUpward(File projectDirectory, String searchStartPath) throws IOException {
        if (!StringUtils.hasText(searchStartPath)) {
            return null;
        }

        File startFile = new File(searchStartPath).getCanonicalFile();
        File currentDirectory = startFile.isFile() ? startFile.getParentFile() : startFile;
        File projectRoot = projectDirectory.getCanonicalFile();
        while (currentDirectory != null && isSameOrChildPath(projectRoot, currentDirectory)) {
            File pom = new File(currentDirectory, "pom.xml");
            if (pom.exists() && pom.isFile()) {
                return currentDirectory.getCanonicalFile();
            }
            currentDirectory = currentDirectory.getParentFile();
        }
        return null;
    }

    private File locateParentMavenProjectDirectory(File projectDirectory, File moduleDirectory) throws IOException {
        File parentByModules = locateParentByModules(projectDirectory, moduleDirectory);
        if (parentByModules != null) {
            return parentByModules;
        }
        return locateParentByRelativePath(projectDirectory, moduleDirectory);
    }

    private File locateParentByModules(File projectDirectory, File moduleDirectory) throws IOException {
        File projectRoot = projectDirectory.getCanonicalFile();
        File currentDirectory = moduleDirectory.getParentFile();
        while (currentDirectory != null && isSameOrChildPath(projectRoot, currentDirectory)) {
            File pom = new File(currentDirectory, "pom.xml");
            if (pom.exists() && pom.isFile() && declaresModule(pom, moduleDirectory)) {
                return currentDirectory.getCanonicalFile();
            }
            currentDirectory = currentDirectory.getParentFile();
        }
        return null;
    }

    private File locateParentByRelativePath(File projectDirectory, File moduleDirectory) throws IOException {
        File modulePom = new File(moduleDirectory, "pom.xml");
        if (!modulePom.exists() || !modulePom.isFile()) {
            return null;
        }

        Model moduleModel = readMavenModel(modulePom);
        Parent parent = moduleModel.getParent();
        if (parent == null) {
            return null;
        }

        String relativePath = parent.getRelativePath();
        if (!StringUtils.hasText(relativePath)) {
            relativePath = "../pom.xml";
        }

        File parentPom = new File(moduleDirectory, relativePath).getCanonicalFile();
        if (parentPom.isDirectory()) {
            parentPom = new File(parentPom, "pom.xml").getCanonicalFile();
        }
        if (!parentPom.exists() || !parentPom.isFile() || !isSameOrChildPath(projectDirectory, parentPom)) {
            return null;
        }

        Model parentModel = readMavenModel(parentPom);
        if (parentMatches(parentModel, parent)) {
            return parentPom.getParentFile().getCanonicalFile();
        }
        return null;
    }

    private boolean declaresModule(File parentPom, File moduleDirectory) throws IOException {
        Model parentModel = readMavenModel(parentPom);
        File parentDirectory = parentPom.getParentFile();
        for (String module : parentModel.getModules()) {
            File declaredModuleDirectory = new File(parentDirectory, module).getCanonicalFile();
            if (declaredModuleDirectory.equals(moduleDirectory.getCanonicalFile())) {
                return true;
            }
        }
        return false;
    }

    private boolean parentMatches(Model parentModel, Parent parent) {
        return valueEquals(getModelGroupId(parentModel), parent.getGroupId())
                && valueEquals(parentModel.getArtifactId(), parent.getArtifactId())
                && valueEquals(getModelVersion(parentModel), parent.getVersion());
    }

    private String getModelGroupId(Model model) {
        if (StringUtils.hasText(model.getGroupId())) {
            return model.getGroupId();
        }
        return model.getParent() == null ? null : model.getParent().getGroupId();
    }

    private String getModelVersion(Model model) {
        if (StringUtils.hasText(model.getVersion())) {
            return model.getVersion();
        }
        return model.getParent() == null ? null : model.getParent().getVersion();
    }

    private boolean valueEquals(String left, String right) {
        return left == null ? right == null : left.equals(right);
    }

    private Model readMavenModel(File pom) throws IOException {
        try (FileReader reader = new FileReader(pom)) {
            return MAVEN_READER.read(reader);
        } catch (XmlPullParserException e) {
            throw new IOException("Failed to parse pom.xml: " + pom.getAbsolutePath(), e);
        }
    }

    private boolean isSameOrChildPath(File parent, File child) throws IOException {
        Path parentPath = parent.getCanonicalFile().toPath();
        Path childPath = child.getCanonicalFile().toPath();
        return childPath.startsWith(parentPath);
    }

    private List<String> buildMavenCompileCommand(BuildCompileRequest request, CompileTarget compileTarget) throws IOException {
        List<String> command = new ArrayList<>();
        File mavenCommand = getMavenCommand(request, compileTarget.getExecutionDirectory());
        List<String> mavenArguments = buildMavenArguments(compileTarget);
        if (isWindows()) {
            command.add("cmd.exe");
            command.add("/c");
            command.add((mavenCommand == null ? "mvn.cmd" : quoteForCmd(mavenCommand.getAbsolutePath()))
                    + " " + toWindowsCommandArguments(mavenArguments));
        } else {
            command.add(mavenCommand == null ? "mvn" : mavenCommand.getAbsolutePath());
            command.addAll(mavenArguments);
        }
        return command;
    }

    private List<String> buildMavenArguments(CompileTarget compileTarget) {
        List<String> arguments = new ArrayList<>();
        if (StringUtils.hasText(compileTarget.getModuleSelector())) {
            arguments.add("-pl");
            arguments.add(compileTarget.getModuleSelector());
            arguments.add("-am");
        }
        arguments.add("-Dmaven.repo.local=" + LOCAL_REPOSITORY_PATH);
        arguments.add("-Dcheckstyle.skip=true");
        arguments.add("-DskipTests");
        arguments.add("dependency:resolve");
        arguments.add("compile");
        return arguments;
    }

    private String toWindowsCommandArguments(List<String> arguments) {
        List<String> formattedArguments = new ArrayList<>();
        for (String argument : arguments) {
            formattedArguments.add(quoteArgumentIfNeeded(argument));
        }
        return String.join(" ", formattedArguments);
    }

    private String quoteArgumentIfNeeded(String argument) {
        if (argument.contains(" ") || argument.contains("&") || argument.contains("(") || argument.contains(")")) {
            return quoteForCmd(argument);
        }
        return argument;
    }

    private File getMavenCommand(BuildCompileRequest request, File mavenProjectDirectory) throws IOException {
        if (StringUtils.hasText(request.getMavenExecutable())) {
            File customMaven = new File(request.getMavenExecutable()).getCanonicalFile();
            if (!customMaven.exists() || !customMaven.isFile()) {
                throw new IllegalArgumentException("mavenExecutable does not exist: " + customMaven.getAbsolutePath());
            }
            return customMaven;
        }

        File mvnwCommand = getMavenWrapper(mavenProjectDirectory);
        if (mvnwCommand != null) {
            return mvnwCommand;
        }

        File mavenHomeCommand = getMavenHomeCommand();
        if (mavenHomeCommand != null) {
            return mavenHomeCommand;
        }

        return findCommandOnPath(isWindows() ? "mvn.cmd" : "mvn");
    }

    private File getMavenWrapper(File mavenProjectDirectory) {
        File mvnw = new File(mavenProjectDirectory, isWindows() ? "mvnw.cmd" : "mvnw");
        return mvnw.exists() ? mvnw : null;
    }

    private File getMavenHomeCommand() throws IOException {
        String mavenHome = System.getenv("MAVEN_HOME");
        if (!StringUtils.hasText(mavenHome)) {
            mavenHome = System.getenv("M2_HOME");
        }
        if (!StringUtils.hasText(mavenHome)) {
            return null;
        }

        File command = new File(new File(mavenHome, "bin"), isWindows() ? "mvn.cmd" : "mvn").getCanonicalFile();
        return command.exists() && command.isFile() ? command : null;
    }

    private File findCommandOnPath(String commandName) throws IOException {
        String path = System.getenv("Path");
        if (!StringUtils.hasText(path)) {
            path = System.getenv("PATH");
        }
        if (!StringUtils.hasText(path)) {
            return null;
        }

        String[] directories = path.split(File.pathSeparator);
        for (String directory : directories) {
            if (!StringUtils.hasText(directory)) {
                continue;
            }
            File command = new File(directory, commandName).getCanonicalFile();
            if (command.exists() && command.isFile()) {
                return command;
            }
        }
        return null;
    }

    private boolean isWindows() {
        return System.getProperty("os.name", "").toLowerCase().contains("win");
    }

    private String quoteForCmd(String value) {
        return "\"" + value.replace("\"", "\\\"") + "\"";
    }

    private List<String> buildGitCloneCommand(String gitUrl, File targetDirectory) {
        List<String> command = new ArrayList<>();
        command.add("git");
        command.add("clone");
        command.add(gitUrl);
        command.add(targetDirectory.getAbsolutePath());
        return command;
    }

    private List<String> buildGitCheckoutCommand(String checkoutRef) {
        List<String> command = new ArrayList<>();
        command.add("git");
        command.add("checkout");
        command.add(checkoutRef);
        return command;
    }

    private CommandResult runCommand(List<String> command, File workingDirectory, long timeoutSeconds) throws Exception {
        return runCommand(command, workingDirectory, timeoutSeconds, null);
    }

    private CommandResult runCommand(List<String> command, File workingDirectory, long timeoutSeconds, String javaHome) throws Exception {
        ProcessBuilder processBuilder = new ProcessBuilder(command);
        processBuilder.directory(workingDirectory);
        processBuilder.redirectErrorStream(true);
        configureJavaHome(processBuilder, javaHome);
        Process process = processBuilder.start();

        ExecutorService executorService = Executors.newSingleThreadExecutor();
        Future<String> outputFuture = executorService.submit(() -> readOutput(process));
        boolean finished = process.waitFor(timeoutSeconds, TimeUnit.SECONDS);
        if (!finished) {
            process.destroyForcibly();
            throw new IllegalStateException("Command timed out: " + String.join(" ", command));
        }

        String output = outputFuture.get(5, TimeUnit.SECONDS);
        executorService.shutdownNow();
        int exitCode = process.exitValue();
        if (exitCode != 0 && isGitCommand(command)) {
            throw new IllegalStateException("Git command failed: " + output);
        }
        return new CommandResult(exitCode, output);
    }

    private void configureJavaHome(ProcessBuilder processBuilder, String javaHome) throws IOException {
        if (!StringUtils.hasText(javaHome)) {
            return;
        }
        File javaHomeDirectory = new File(javaHome).getCanonicalFile();
        File javaCommandDirectory = new File(javaHomeDirectory, "bin");
        if (!javaHomeDirectory.exists() || !javaHomeDirectory.isDirectory()) {
            throw new IllegalArgumentException("javaHome does not exist: " + javaHomeDirectory.getAbsolutePath());
        }
        if (!javaCommandDirectory.exists() || !javaCommandDirectory.isDirectory()) {
            throw new IllegalArgumentException("javaHome/bin does not exist: " + javaCommandDirectory.getAbsolutePath());
        }

        processBuilder.environment().put("JAVA_HOME", javaHomeDirectory.getAbsolutePath());
        String pathKey = processBuilder.environment().containsKey("Path") ? "Path" : "PATH";
        String currentPath = processBuilder.environment().get(pathKey);
        if (currentPath == null) {
            currentPath = "";
        }
        processBuilder.environment().put(pathKey, javaCommandDirectory.getAbsolutePath() + File.pathSeparator + currentPath);
    }

    private String readOutput(Process process) throws IOException {
        StringBuilder output = new StringBuilder();
        Charset charset = Charset.defaultCharset();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(process.getInputStream(), charset))) {
            String line;
            while ((line = reader.readLine()) != null) {
                output.append(line).append(System.lineSeparator());
            }
        }
        return output.toString();
    }

    private boolean isGitCommand(List<String> command) {
        return !command.isEmpty() && "git".equals(command.get(0));
    }

    private long timeoutSeconds(BuildCompileRequest request) {
        Long timeoutSeconds = request.getTimeoutSeconds();
        if (timeoutSeconds == null || timeoutSeconds <= 0) {
            return DEFAULT_TIMEOUT_SECONDS;
        }
        return timeoutSeconds;
    }

    private void deleteDirectory(Path directory) throws IOException {
        if (!Files.exists(directory)) {
            return;
        }
        try (Stream<Path> paths = Files.walk(directory)) {
            List<Path> sortedPaths = new ArrayList<>();
            paths.forEach(sortedPaths::add);
            Collections.sort(sortedPaths, Collections.reverseOrder());
            for (Path path : sortedPaths) {
                Files.delete(path);
            }
        }
    }

    private static class CommandResult {

        private final int exitCode;

        private final String output;

        private CommandResult(int exitCode, String output) {
            this.exitCode = exitCode;
            this.output = output;
        }

        private int getExitCode() {
            return exitCode;
        }

        private String getOutput() {
            return output;
        }
    }

    private static class CompileTarget {

        private final File executionDirectory;

        private final File moduleDirectory;

        private final String moduleSelector;

        private CompileTarget(File executionDirectory, File moduleDirectory, String moduleSelector) {
            this.executionDirectory = executionDirectory;
            this.moduleDirectory = moduleDirectory;
            this.moduleSelector = moduleSelector;
        }

        private File getExecutionDirectory() {
            return executionDirectory;
        }

        private File getModuleDirectory() {
            return moduleDirectory;
        }

        private String getModuleSelector() {
            return moduleSelector;
        }
    }
}
