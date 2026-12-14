local formatter_script = vim.fn.stdpath("config") .. "/scripts/wusd_sql_format.py"

return {
  {
    "stevearc/conform.nvim",
    init = function()
      vim.api.nvim_create_user_command("WusdSqlFormat", function()
        require("conform").format({
          async = true,
          formatters = { "wusd_sql" },
        })
      end, { desc = "Format PostgreSQL SQL with aligned table definitions" })
    end,
    opts = function(_, opts)
      opts.formatters.wusd_sql = {
        command = "python3",
        args = { formatter_script, "$FILENAME" },
        stdin = true,
      }
    end,
  },
}
