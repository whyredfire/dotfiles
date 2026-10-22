return {
    {
        "MeanderingProgrammer/render-markdown.nvim",
        dependencies = { "nvim-treesitter/nvim-treesitter", "nvim-tree/nvim-web-devicons" },
        ft = { "markdown" },
        keys = {
            { "<leader>mp", "<cmd>RenderMarkdown buf_toggle<CR>", desc = "toggle markdown preview" },
        },
        opts = {},
    },
}
