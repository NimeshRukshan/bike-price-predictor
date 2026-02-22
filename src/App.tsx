import React from 'react';
import { Box } from '@mui/material';
import Navbar from './components/Navbar';
import BikeValuationPage from './pages/BikeValuationPage';

const App: React.FC = () => {
  return (
    <Box sx={{ minHeight: '100vh', bgcolor: '#f1f5f9' }}>
      <Navbar />
      <BikeValuationPage />
    </Box>
  );
};

export default App;
