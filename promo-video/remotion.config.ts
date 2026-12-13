import { Config } from '@remotion/cli/config'
import { enableTailwind } from '@remotion/tailwind-v4'
import { resolve } from 'node:path'

// Serve the original screenshots. There is only one checked-in copy of each.
Config.setPublicDir(resolve('../docs/assets'))
Config.overrideWebpackConfig(enableTailwind)
Config.setVideoImageFormat('jpeg')
Config.setJpegQuality(92)
Config.setOverwriteOutput(true)
