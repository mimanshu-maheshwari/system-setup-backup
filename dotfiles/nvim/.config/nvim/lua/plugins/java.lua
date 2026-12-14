local function filter_bundles(bundles)
  local excluded = {
    ["com.microsoft.java.test.runner-jar-with-dependencies.jar"] = true,
    ["jacocoagent.jar"] = true,
  }
  -- JDTLS already ships some of the same OSGi bundles as Java Test.
  for _, jar in ipairs(vim.fn.glob("$MASON/share/jdtls/plugins/*.jar", false, true)) do
    excluded[vim.fs.basename(jar)] = true
  end

  local seen = {}
  return vim.tbl_filter(function(jar)
    local path = vim.uv.fs_realpath(jar)
    if not path or seen[path] or excluded[vim.fs.basename(path)] then
      return false
    end
    seen[path] = true
    return true
  end, bundles)
end

return {
  "mfussenegger/nvim-jdtls",
  opts = function(_, opts)
    -- Gradle's Tooling API runs inside JDTLS. Its system properties also apply
    -- to the separate annotation-processor model request, which replaces the CLI arguments.
    vim.list_extend(opts.cmd, {
      "--jvm-arg=-Dorg.gradle.parallel=false",
      "--jvm-arg=-Dorg.gradle.tooling.parallel=false",
    })
    opts.settings.java.import = vim.tbl_deep_extend("force", opts.settings.java.import or {}, {
      gradle = { annotationProcessing = { enabled = true } },
    })

    opts.root_dir = function(path)
      local build_root = vim.fs.root(path, { { "gradlew", "settings.gradle", "settings.gradle.kts", "mvnw", ".mvn" } })
      if build_root then
        return build_root
      end
      local git_root = vim.fs.root(path, ".git")
      if git_root and vim.uv.fs_stat(vim.fs.joinpath(git_root, "pom.xml")) then
        return git_root
      end
      return vim.fs.root(path, { { "pom.xml", "build.gradle", "build.gradle.kts", "build.xml", ".project" } })
        or vim.fs.dirname(path)
    end
    opts.project_name = function(root)
      return vim.fs.basename(root) .. "-" .. vim.fn.sha256(root):sub(1, 16)
    end

    opts.jdtls = function(config)
      config.init_options.settings = config.settings
      config.init_options.bundles = filter_bundles(config.init_options.bundles)
      -- nvim-jdtls checks the commands advertised in the initialize response.
      config.capabilities =
        vim.tbl_deep_extend("force", config.capabilities or vim.lsp.protocol.make_client_capabilities(), {
          workspace = { executeCommand = { dynamicRegistration = false } },
        })
    end
  end,
}
