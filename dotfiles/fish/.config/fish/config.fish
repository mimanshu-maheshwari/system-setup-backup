if status is-interactive

    fish_add_path ~/.local/bin

    set -g fish_greeting
    alias l="eza -l --icons --colour --git"
    alias lt="eza -lT --icons --colour --git"

    # Enable Vim keybindings
    fish_vi_key_bindings

    # Smart directory navigation
    zoxide init fish | source

    # Starship prompt
    starship init fish | source

end

if status is-interactive
    and set -q ALACRITTY
    and not set -q TMUX
    exec tmux new-session -A -s main
end
