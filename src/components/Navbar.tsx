import React from 'react';
import { AppBar, Toolbar, Typography, Box } from '@mui/material';
import { Bike } from 'lucide-react';

const Navbar: React.FC = () => {
  return (
    <AppBar
      position="fixed"
      elevation={0}
      sx={{
        bgcolor: 'rgba(255,255,255,0.92)',
        backdropFilter: 'blur(12px)',
        borderBottom: '1px solid #e2e8f0',
      }}
    >
      <Toolbar sx={{ justifyContent: 'space-between', py: 1 }}>
        {/* Logo */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
          <Box
            sx={{
              p: 1,
              borderRadius: 2,
              bgcolor: 'rgba(230,57,70,0.08)',
              display: 'flex',
              alignItems: 'center',
            }}
          >
            <Bike color="#e63946" size={26} />
          </Box>
          <Typography
            variant="h6"
            sx={{
              fontWeight: 800,
              color: '#0f172a',
              textDecoration: 'none',
              letterSpacing: 1.5,
              fontSize: '1.25rem',
            }}
          >
            BikePrice<span style={{ color: '#e63946', fontWeight: 900 }}>Predictor</span>
          </Typography>
        </Box>

        {/* Student info badge */}
        <Box
          sx={{
            display: { xs: 'none', md: 'flex' },
            px: 3,
            py: 1,
            borderRadius: 6,
            bgcolor: 'rgba(230,57,70,0.06)',
            border: '1px solid rgba(230,57,70,0.18)',
            color: '#c1121f',
            fontWeight: 600,
            fontSize: '0.9rem',
            letterSpacing: 0.5,
          }}
        >
          Fernando W N R | 214064R | Machine Learning Assignment
        </Box>
      </Toolbar>
    </AppBar>
  );
};

export default Navbar;
