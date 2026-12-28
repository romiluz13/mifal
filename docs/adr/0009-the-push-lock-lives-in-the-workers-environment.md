# The push lock lives in the worker's environment, and stops mistakes, not intent

Pushing is kept for the human, but a worker can push: auto mode in Claude Code allows it, and words in a brief can be lost. A small script starts the worker with Git settings in its environment that turn every push to the project's remotes into an error. Commits, local merges and reading from the remote go on, and pushes to other addresses, such as a test's own local repository, still work.

An agent that clears the variables, a remote with its own `pushurl`, and tools that do not push through Git (`gh pr merge`) get past it, and the text says so.

Rejected: a pre-push hook or a line in the repository's Git settings (they change a user's files and would lock the human too), a separate account without rights (it needs setup that only the human can do), and words alone (a long session can drop them).
